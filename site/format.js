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

const POSITION_GROUPS = [
  { code: "G", label: "Goalkeeper" },
  { code: "D", label: "Defenders" },
  { code: "M", label: "Midfielders" },
  { code: "F", label: "Forwards" },
];

// The five kinds footy/report.py writes, in display order.
const INSIGHT_GROUPS = [
  { title: "Strengths", kind: "strength" },
  { title: "Weaknesses", kind: "weakness" },
  { title: "What didn't work", kind: "misfit" },
  { title: "Suggested approach", kind: "tactic" },
  { title: "Changes for different situations", kind: "tweak" },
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

/**
 * Format an ISO timestamp ("2026-12-22T09:00:00Z") as
 * "Updated Tuesday 22 December 2026 at 09:00 UTC".
 */
export function formatGeneratedAt(isoTimestamp) {
  if (!isoTimestamp) {
    return "";
  }
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) {
    return `Updated ${isoTimestamp}`;
  }
  const isoDate = parsed.toISOString().slice(0, 10);
  const hh = String(parsed.getUTCHours()).padStart(2, "0");
  const mm = String(parsed.getUTCMinutes()).padStart(2, "0");
  return `Updated ${formatDate(isoDate)} at ${hh}:${mm} UTC`;
}

/**
 * Convert a venue code ("H" or "A") to a full word.
 */
export function formatVenue(venue) {
  if (venue === "H") {
    return "Home";
  }
  if (venue === "A") {
    return "Away";
  }
  return String(venue ?? "");
}

/**
 * Convert a form result code ("W", "D", or "L") to a full word.
 */
export function formatFormResult(result) {
  if (result === "W") {
    return "Win";
  }
  if (result === "D") {
    return "Draw";
  }
  if (result === "L") {
    return "Loss";
  }
  return String(result ?? "");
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

/**
 * Group predicted starters by position in display order:
 * Goalkeeper (G), Defenders (D), Midfielders (M), Forwards (F), then any other code.
 */
export function groupPlayersByPosition(players) {
  if (!Array.isArray(players) || players.length === 0) {
    return [];
  }
  const byCode = new Map();
  for (const player of players) {
    const code = player?.position ?? "Other";
    if (!byCode.has(code)) {
      byCode.set(code, []);
    }
    byCode.get(code).push(player);
  }

  const groups = [];
  for (const { code, label } of POSITION_GROUPS) {
    if (byCode.has(code)) {
      groups.push({ code, label, players: byCode.get(code) });
      byCode.delete(code);
    }
  }
  for (const [code, remaining] of byCode.entries()) {
    groups.push({ code, label: code, players: remaining });
  }
  return groups;
}

/**
 * Group team insights into ordered categories for display.
 * Unrecognized kinds are preserved at the end rather than dropped.
 */
export function groupInsights(insights) {
  if (!Array.isArray(insights) || insights.length === 0) {
    return [];
  }

  const kindToTitle = new Map(INSIGHT_GROUPS.map(({ kind, title }) => [kind, title]));

  const buckets = new Map();
  for (const insight of insights) {
    const rawKind = String(insight?.kind ?? "").toLowerCase();
    const title = kindToTitle.get(rawKind) ?? (insight?.kind || "Other");
    if (!buckets.has(title)) {
      buckets.set(title, []);
    }
    buckets.get(title).push(insight);
  }

  const ordered = [];
  for (const group of INSIGHT_GROUPS) {
    if (buckets.has(group.title)) {
      ordered.push({ title: group.title, items: buckets.get(group.title) });
      buckets.delete(group.title);
    }
  }
  for (const [title, items] of buckets.entries()) {
    ordered.push({ title, items });
  }
  return ordered;
}

/**
 * Compare lineup test averages as displayed to one decimal place.
 * Higher average correct starters is better.
 */
export function compareLineupTest(modelCorrect, sameAsLastCorrect) {
  const modelRounded = Number(modelCorrect.toFixed(1));
  const baselineRounded = Number(sameAsLastCorrect.toFixed(1));
  if (modelRounded > baselineRounded) {
    return "model";
  }
  if (modelRounded < baselineRounded) {
    return "same_as_last";
  }
  return "tied";
}
