// What the starting page opens with: which matches, in which order, in which
// colours. Nothing here touches the page, so the tests can cover it.
import { matchesOf } from "./favourites.js";
import { formatDate, kickoffInIndia, matchColours, roundPercents, UNKNOWN_CLUB } from "./format.js";
import { TEAM_COLOURS, TEAM_FIELDS } from "./teams.js";

const NEXT = 10; // the closest match is looked for among this many
const APART = 62; // two colours nearer than this, in steps of red, green and blue, look like one flag

const club = (name) => (Object.hasOwn(TEAM_FIELDS, name)
  ? { kits: TEAM_COLOURS[name], fields: TEAM_FIELDS[name] } : UNKNOWN_CLUB);
const parts = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

/**
 * The two flags. Each club flies its own first colour, unless they would look
 * the same. That is less strict than on a match page (see matchColours), because
 * here each club's name is written on its flag.
 */
export function flagsOf(home, away) {
  const [h, a] = [club(home).fields[0], club(away).fields[0]];
  const other = parts(a);
  const far = Math.hypot(...parts(h).map((value, i) => value - other[i])) > APART;
  return far ? [h, a] : matchColours(club(home), club(away)).fields;
}

const started = ({ date, time }, now) => now >= Date.parse(`${date}T${time ?? "23:59"}:00+05:30`);

/** Every match that has not begun, of all competitions, in order of kickoff. */
export function comingMatches(leagues, now = Date.now()) {
  return leagues.flatMap(({ code, name, fixtures }) => fixtures.map((fixture) => {
    const kickoff = kickoffInIndia(code, fixture.date, fixture.time);
    const [weekday, day, month] = formatDate(kickoff.date).split(" ");
    return { ...fixture, league: { code, name }, kickoff,
      percents: roundPercents([fixture.probs.home, fixture.probs.draw, fixture.probs.away]),
      flags: flagsOf(fixture.home, fixture.away),
      when: `${weekday.slice(0, 3)} ${day} ${month.slice(0, 3)}, ${kickoff.time ? `${kickoff.time} IST` : "time to come"}` };
  })).filter(({ kickoff }) => !started(kickoff, now))
    .sort((a, b) => `${a.kickoff.date} ${a.kickoff.time ?? "~"}`.localeCompare(`${b.kickoff.date} ${b.kickoff.time ?? "~"}`));
}

/** The closest of a competition's next ten matches; the earlier one if two are as close. */
export function closest(matches, code) {
  const gap = ({ probs }) => Math.abs(probs.home - probs.away);
  return matches.filter(({ league }) => league.code === code).slice(0, NEXT)
    .reduce((best, match) => (best && gap(best) <= gap(match) ? best : match), null);
}

/** The matches the first screen goes through: the favourites' next one, then the closest of each competition. */
export function openingSteps(matches, leagues, names, now = Date.now()) {
  const steps = leagues.map(({ code, name }) => ({ name, match: closest(matches, code) })).filter(({ match }) => match);
  const [own] = matchesOf(names, matches, now);
  if (!own) {
    return steps;
  }
  return [{ name: names.includes(own.home) ? own.home : own.away, match: own, own: true }, ...steps];
}
