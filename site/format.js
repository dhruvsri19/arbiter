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
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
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
 * Lower Brier score means better calibrated probability forecasts.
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
