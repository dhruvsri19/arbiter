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

/** An exact moment in IST: "2027-01-19T20:00:00Z" -> { date: "2027-01-20", time: "01:30" }. */
export const momentInIndia = (iso) => clockIn(IST, new Date(iso));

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

/** Scores get an en dash wherever they appear: "a 0-6" -> "a 0–6". */
export const enDash = (text) => text.replace(/(\d)-(?=\d)/g, "$1–");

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

/** How well two colours read on each other, from 1 (not at all) to 21. */
export function contrast(a, b) {
  const [dark, light] = [luminance(a), luminance(b)].sort((x, y) => x - y);
  return (light + 0.05) / (dark + 0.05);
}

/** Black or white, whichever is easier to read on this colour. */
export const inkOn = (hex) => (contrast(hex, "#ffffff") >= contrast(hex, "#000000") ? "#ffffff" : "#000000");

const channels = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const toHex = (values) => `#${values.map((value) => value.toString(16).padStart(2, "0")).join("")}`;
const distance = (a, b) => Math.hypot(...channels(a).map((value, i) => value - channels(b)[i]));

/**
 * One colour per team. As with real kits, the away team changes when the two
 * are too alike: to its second colour, or to grey if that is no better.
 */
export function kitColours(home, away, changeKit = "#6b7280") {
  const ALIKE = 110;
  const pick = away.find((colour) => distance(colour, home[0]) > ALIKE);
  return [home[0], pick ?? changeKit];
}

export const NIGHT = "#0b0c0f"; // the page; the same value as --night in style.css
export const UNKNOWN_CLUB = { kits: ["#6b7280", "#d1d5db"], fields: ["#4a505c", "#4a505c"] };

/**
 * A club's field colour turned up until it stands out from the page (4:1), for
 * bars and the score map. White text still reads on it, because 4:1 against
 * the page leaves more than 4.5:1 against white.
 */
export function brighten(hex) {
  let colour = hex;
  while (contrast(colour, NIGHT) < 4) {
    colour = toHex(channels(colour).map((value) => Math.min(255, Math.ceil(value * 1.04))));
  }
  return colour;
}

/**
 * The two colours behind a match. Each club brings [main, change], both dark
 * enough for white text. Red and dark red are one colour in different light,
 * so they are compared after turning both up. If they are alike the away side
 * changes, as it does with its kit.
 */
export function fieldColours(home, away) {
  const ALIKE = 45;
  const pick = away.find((colour) => distance(brighten(colour), brighten(home[0])) > ALIKE);
  return [home[0], pick ?? UNKNOWN_CLUB.fields[0]];
}

/** Whether a shirt could be taken for a field colour, as it is or in brighter light. */
const passesFor = (kit, field) => Math.min(distance(kit, field), distance(brighten(kit), brighten(field))) < 50;

// What the away side wears when all its own colours belong to the home side here.
const NEUTRAL = { kits: ["#34373e", "#f7d23e", "#1f9aa8"], fields: ["#34373e", "#946200", "#1f6f78"] };

/**
 * Shirt and field colours of a match. A colour must mean the same club on the
 * whole page, so the away side takes its first pair in which the shirts differ,
 * the fields differ, and neither side's shirt looks like the other's field.
 * A club is { kits: [main, change], fields: [main, change] }.
 */
export function matchColours(home, away) {
  const kits = [...away.kits, ...NEUTRAL.kits];
  const fields = [...away.fields, ...NEUTRAL.fields];
  const fits = (kit, i) => kitColours(home.kits, [kit])[1] === kit && fieldColours(home.fields, [fields[i]])[1] === fields[i]
    && !passesFor(kit, home.fields[0]) && !passesFor(home.kits[0], fields[i]);
  const chosen = Math.max(kits.findIndex(fits), 0); // a test makes sure that every pair of clubs finds one
  return { kits: [home.kits[0], kits[chosen]], fields: [home.fields[0], fields[chosen]] };
}

/**
 * The background of a match: home colour from the left, away colour from the
 * right, and a dark band where the chance of a draw sits. So the likelier side
 * holds more of the picture. percents are [home, draw, away].
 */
export function fieldGradient([home, away], [homeWin, draw], space = "") {
  const middle = homeWin + draw / 2;
  const homeEnds = Math.max(homeWin - 20, 0);
  const awayStarts = Math.min(homeWin + draw + 20, 100);
  return `linear-gradient(90deg${space}, ${home} ${homeEnds}%, ${NIGHT} ${Math.max(middle - 3, 0)}%, ${NIGHT} ${Math.min(middle + 3, 100)}%, ${away} ${awayStarts}%)`;
}
