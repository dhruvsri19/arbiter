const WEEKDAYS = [
  "Sunday",
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
];

const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

/**
 * Round outcome probabilities into whole percentages that always sum to 100
 * using the largest-remainder method (ties go to the earlier item).
 */
export function roundPercents(probs) {
  const total = probs.reduce((sum, p) => sum + p, 0);
  if (total <= 0) {
    return probs.map(() => 0);
  }

  // Round to 9 decimal places before floor so IEEE-754 noise (e.g. 28.999999999999996)
  // does not skew remainders or break exact ties.
  const exact = probs.map((p) => Math.round(((p / total) * 100) * 1e9) / 1e9);
  const floors = exact.map((v) => Math.floor(v));
  const remaining = 100 - floors.reduce((sum, v) => sum + v, 0);

  const byRemainder = exact
    .map((v, index) => ({ rem: v - floors[index], index }))
    .sort((a, b) => (b.rem !== a.rem ? b.rem - a.rem : a.index - b.index));

  for (let i = 0; i < remaining; i += 1) {
    floors[byRemainder[i].index] += 1;
  }
  return floors;
}

/**
 * Format an ISO date string ("2026-12-26") as "Saturday 26 December 2026"
 * using UTC so the calendar day never shifts in any local time zone.
 */
export function formatDate(isoDate) {
  const [year, month, day] = isoDate.split("-").map(Number);
  const utcDate = new Date(Date.UTC(year, month - 1, day));
  const weekday = WEEKDAYS[utcDate.getUTCDay()];
  const monthName = MONTHS[month - 1];
  return `${weekday} ${day} ${monthName} ${year}`;
}

/**
 * Format an ISO date string ("2026-12-26") compactly as "26 Dec 2026"
 * for narrow tables and match lists.
 */
export function formatShortDate(isoDate) {
  const [year, month, day] = isoDate.split("-").map(Number);
  const monthName = MONTHS[month - 1].slice(0, 3);
  return `${day} ${monthName} ${year}`;
}

// Every time on the site is shown in Indian Standard Time.
const IST = "Asia/Kolkata";
// The data files give kickoffs in the league's own time (see footy/fixtures.py).
const LEAGUE_ZONES = { E0: "Europe/London", SP1: "Europe/Madrid", CL: "Europe/Paris" };

/** The clock in a time zone at one moment: { date: "2026-12-27", time: "01:30" }. */
function clockIn(zone, moment) {
  const parts = Object.fromEntries(new Intl.DateTimeFormat("en-GB", {
    timeZone: zone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
  }).formatToParts(moment).map(({ type, value }) => [type, value]));
  return { date: `${parts.year}-${parts.month}-${parts.day}`, time: `${parts.hour}:${parts.minute}` };
}

/**
 * A kickoff in IST. An evening match in Europe is often the next day in India,
 * so the date can change too. Without a time, only the league's date is known.
 */
export function kickoffInIndia(code, date, time) {
  const zone = LEAGUE_ZONES[code];
  if (!time || !zone) {
    return { date, time: null };
  }
  // Pretend the league's clock shows UTC, then see how far off that is.
  const guess = Date.parse(`${date}T${time}:00Z`);
  const shown = clockIn(zone, guess);
  const offset = Date.parse(`${shown.date}T${shown.time}:00Z`) - guess;
  return clockIn(IST, guess - offset);
}

/** "2026-12-22T18:03:00Z" -> "Updated 22 Dec, 23:33 IST". Empty without a usable time. */
export function formatGeneratedAt(isoTimestamp) {
  const time = new Date(isoTimestamp || NaN);
  if (Number.isNaN(time.getTime())) {
    return "";
  }
  const clock = clockIn(IST, time);
  return `Updated ${formatShortDate(clock.date).replace(/ \d+$/, "")}, ${clock.time} IST`;
}

/**
 * Return the probability the model gave to the actual match outcome ("H", "D", or "A").
 */
export function actualResultChance(entry) {
  if (!entry || !entry.probs) {
    return null;
  }
  if (entry.result === "H") {
    return entry.probs.home ?? null;
  }
  if (entry.result === "D") {
    return entry.probs.draw ?? null;
  }
  if (entry.result === "A") {
    return entry.probs.away ?? null;
  }
  return null;
}

/**
 * Group fixtures into [{ date, fixtures }] while preserving input order.
 */
export function groupByDate(fixtures) {
  const groups = new Map();
  for (const fixture of fixtures) {
    if (!groups.has(fixture.date)) {
      groups.set(fixture.date, []);
    }
    groups.get(fixture.date).push(fixture);
  }
  return Array.from(groups, ([date, items]) => ({ date, fixtures: items }));
}

/**
 * Compare two Brier scores as displayed to three decimal places.
 * A lower Brier score means more accurate probabilities.
 */
export function compareBrier(modelBrier, otherBrier) {
  const modelRounded = Number(modelBrier.toFixed(3));
  const otherRounded = Number(otherBrier.toFixed(3));
  if (modelRounded < otherRounded) {
    return "better than";
  }
  if (modelRounded > otherRounded) {
    return "worse than";
  }
  return "equal to";
}

/** The id footy/preview.py gives a match: "E0_Newcastle_Man-City". */
export function matchId(code, home, away) {
  return `${code}_${home}_${away}`.replaceAll(" ", "-").replaceAll("'", "");
}

/** 1 -> "1st", 2 -> "2nd", 11 -> "11th". */
export function ordinal(n) {
  const teen = n % 100 >= 11 && n % 100 <= 13;
  return n + (teen ? "th" : { 1: "st", 2: "nd", 3: "rd" }[n % 10] ?? "th");
}

/** "#d3141f" -> how bright it looks, from 0 (black) to 1 (white), as WCAG defines it. */
export function luminance(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Black or white, whichever is easier to read on this colour. */
export function inkOn(hex) {
  const light = luminance(hex);
  return 1.05 / (light + 0.05) >= (light + 0.05) / 0.05 ? "#ffffff" : "#000000";
}

function distance(a, b) {
  const part = (hex, i) => parseInt(hex.slice(i, i + 2), 16);
  return Math.hypot(...[1, 3, 5].map((i) => part(a, i) - part(b, i)));
}

/**
 * One colour per team. As with real kits, the away team changes when the two
 * are too alike: to its second colour, or to grey if that is no better.
 */
export function kitColours(home, away, changeKit = "#6b7280") {
  const ALIKE = 110;
  const pick = away.find((colour) => distance(colour, home[0]) > ALIKE);
  return [home[0], pick ?? changeKit];
}
