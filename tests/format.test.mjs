import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

import {
  brighten,
  compareBrier,
  contrast,
  enDash,
  fieldColours,
  fieldGradient,
  formatDate,
  formatGeneratedAt,
  formatShortDate,
  groupByDate,
  inkOn,
  kickoffInIndia,
  kitColours,
  matchColours,
  momentInIndia,
  NIGHT,
  ordinal,
  roundPercents,
} from "../site/format.js";
import { TEAM_COLOURS, TEAM_CRESTS, TEAM_FIELDS } from "../site/teams.js";

test("roundPercents sums to 100 using largest remainder", () => {
  assert.deepEqual(roundPercents([0.5312, 0.2454, 0.2234]), [53, 25, 22]);
  assert.deepEqual(roundPercents([0.2101, 0.2399, 0.55]), [21, 24, 55]);
});

test("roundPercents breaks remainder ties in favour of earlier items", () => {
  assert.deepEqual(roundPercents([0.335, 0.335, 0.33]), [34, 33, 33]);
  assert.deepEqual(roundPercents([0.2, 0.405, 0.395]), [20, 41, 39]);
});

test("roundPercents still sums to 100 when inputs sum to 0.9999 or 1.0001", () => {
  const low = roundPercents([0.3333, 0.3333, 0.3333]);
  assert.equal(low.reduce((a, b) => a + b, 0), 100);
  assert.deepEqual(low, [34, 33, 33]);

  const high = roundPercents([0.5001, 0.25, 0.25]);
  assert.equal(high.reduce((a, b) => a + b, 0), 100);
  assert.deepEqual(high, [50, 25, 25]);
});

test("formatDate formats ISO dates without timezone shifts", () => {
  assert.equal(formatDate("2026-12-26"), "Saturday 26 December 2026");
  assert.equal(formatDate("2026-01-01"), "Thursday 1 January 2026");
});

test("groupByDate groups fixtures by date while keeping order", () => {
  const f1 = { date: "2026-12-26", home: "Aston Villa", away: "Leeds" };
  const f2 = { date: "2026-12-26", home: "Arsenal", away: "Chelsea" };
  const f3 = { date: "2026-12-27", home: "Nott'm Forest", away: "Man City" };

  assert.deepEqual(groupByDate([f1, f2, f3]), [
    { date: "2026-12-26", fixtures: [f1, f2] },
    { date: "2026-12-27", fixtures: [f3] },
  ]);
  assert.deepEqual(groupByDate([]), []);
});

test("compareBrier compares values rounded to three decimal places", () => {
  assert.equal(compareBrier(0.551, 0.552), "better than");
  assert.equal(compareBrier(0.6004, 0.6006), "better than");

  assert.equal(compareBrier(0.552, 0.551), "worse than");
  assert.equal(compareBrier(0.6016, 0.6014), "worse than");

  assert.equal(compareBrier(0.601, 0.601), "equal to");
  assert.equal(compareBrier(0.6014, 0.6011), "equal to");
  assert.equal(compareBrier(0.6006, 0.6014), "equal to");
});

test("formatShortDate formats ISO dates compactly in UTC", () => {
  assert.equal(formatShortDate("2026-12-19"), "19 Dec 2026");
  assert.equal(formatShortDate("2025-05-11"), "11 May 2025");
});

test("formatGeneratedAt formats timestamps in UTC and handles empty or invalid input", () => {
  assert.equal(
    formatGeneratedAt("2026-12-22T09:05:00Z"),
    "Updated 22 Dec, 14:35 IST"
  );
  assert.equal(formatGeneratedAt(""), "");
  assert.equal(formatGeneratedAt(null), "");
  assert.equal(formatGeneratedAt("not-a-date"), "");
});

test("ordinal handles the teens", () => {
  assert.deepEqual([1, 2, 3, 4, 11, 12, 13, 21, 22].map(ordinal), ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd"]);
});

test("inkOn picks the readable colour", () => {
  assert.equal(inkOn("#ffffff"), "#000000");
  assert.equal(inkOn("#14204a"), "#ffffff");
  assert.equal(inkOn("#fde100"), "#000000");
});

test("the away team changes colour when the two would look alike", () => {
  assert.deepEqual(kitColours(["#111111", "#ffffff"], ["#7fbdea", "#10284f"]), ["#111111", "#7fbdea"]);
  assert.deepEqual(kitColours(["#c0101f", "#f7d23e"], ["#d3141f", "#111111"]), ["#c0101f", "#111111"]);
  assert.deepEqual(kitColours(["#ffffff", "#111111"], ["#ffffff", "#fefefe"]), ["#ffffff", "#6b7280"]);
});

test("kickoffs are shown in Indian time, on the right day", () => {
  assert.deepEqual(kickoffInIndia("E0", "2026-12-26", "20:00"), { date: "2026-12-27", time: "01:30" });
  assert.deepEqual(kickoffInIndia("SP1", "2027-01-02", "14:00"), { date: "2027-01-02", time: "18:30" });
  assert.deepEqual(kickoffInIndia("E0", "2027-04-10", "15:00"), { date: "2027-04-10", time: "19:30" }); // summer time
  assert.deepEqual(kickoffInIndia("CL", "2027-01-19", null), { date: "2027-01-19", time: null });
});

test("white text reads on every club's field colours, and their bright form shows on the page", () => {
  for (const [name, colours] of Object.entries(TEAM_FIELDS)) {
    for (const colour of colours) {
      assert.ok(contrast(colour, "#ffffff") >= 4.5, `${name} ${colour}`);
      assert.ok(contrast(brighten(colour), "#ffffff") >= 4.5, `${name} ${colour} brightened`);
      assert.ok(contrast(brighten(colour), NIGHT) >= 4, `${name} ${colour} against the page`);
    }
  }
});

test("every club has a crest or a colour in both tables", () => {
  for (const name of [...Object.keys(TEAM_CRESTS), ...Object.keys(TEAM_COLOURS)]) {
    assert.ok(TEAM_FIELDS[name] && TEAM_COLOURS[name], name);
  }
});

test("the away field changes when both are alike, even if one is darker", () => {
  assert.deepEqual(fieldColours(["#c4121d", "#34373e"], ["#8f0e17", "#34373e"]), ["#c4121d", "#34373e"]);
  assert.deepEqual(fieldColours(["#1c2a5e"], ["#c8141e", "#34373e"]), ["#1c2a5e", "#c8141e"]);
  assert.deepEqual(fieldColours(["#c4121d"], ["#c8141e", "#cf1523"]), ["#c4121d", "#4a505c"]);
});

const clubOf = (name) => ({ kits: TEAM_COLOURS[name], fields: TEAM_FIELDS[name] });
const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const apart = (a, b) => Math.hypot(...rgb(a).map((value, i) => value - rgb(b)[i]));

test("a colour means the same club everywhere, for every pair of clubs in every league", () => {
  for (const home of Object.keys(TEAM_FIELDS)) { // all pairs, so also every pair within a league and every European one
    for (const away of Object.keys(TEAM_FIELDS)) {
      if (home === away) {
        continue;
      }
      const { kits, fields } = matchColours(clubOf(home), clubOf(away));
      for (const [what, a, b] of [["shirts", ...kits], ["away shirt on home field", kits[1], fields[0]], ["home shirt on away field", kits[0], fields[1]]]) {
        assert.ok(apart(a, b) >= 50, `${home} v ${away}: ${what} ${a} ${b}`);
        assert.ok(what === "shirts" || apart(brighten(a), brighten(b)) >= 50, `${home} v ${away}: ${what} in bright light ${a} ${b}`);
      }
      assert.ok(apart(...fields.map(brighten)) > 45, `${home} v ${away}: fields ${fields}`);
    }
  }
});

test("a draw on the score map has no filling, so no club's colour can look like it", async () => {
  const css = await readFile(new URL("../site/style.css", import.meta.url), "utf8");
  assert.match(css, /\.score-cell--draw \{ background: none; border: /);
});

test("shirt and field change together", () => {
  const { kits, fields } = matchColours(clubOf("Aston Villa"), clubOf("Liverpool")); // the reds clash only as shirts
  assert.deepEqual([kits[1], fields[1]], [TEAM_COLOURS.Liverpool[1], TEAM_FIELDS.Liverpool[1]]);
});

test("the dark band sits where the draw is, and never runs backwards", () => {
  assert.equal(fieldGradient(["#111111", "#222222"], [40, 30, 30]),
    `linear-gradient(90deg, #111111 20%, ${NIGHT} 52%, ${NIGHT} 58%, #222222 90%)`);
  for (const percents of [[88, 8, 4], [3, 10, 87], [40, 30, 30], [96, 3, 1]]) {
    const stops = [...fieldGradient(["#111111", "#222222"], percents).matchAll(/([\d.]+)%/g)].map((found) => Number(found[1]));
    assert.deepEqual(stops, [...stops].sort((a, b) => a - b), String(percents));
  }
});

test("scores are written with an en dash, words keep their hyphen", () => {
  assert.equal(enDash("What does a 0-6 do after half-time?"), "What does a 0–6 do after half-time?");
  assert.equal(enDash("4-2-3-1"), "4–2–3–1");
});

test("an exact moment is shown in IST, across midnight and the summer time change", () => {
  assert.deepEqual(momentInIndia("2027-01-19T20:00:00Z"), { date: "2027-01-20", time: "01:30" });
  assert.deepEqual(momentInIndia("2027-04-03T14:00:00Z"), { date: "2027-04-03", time: "19:30" });
});
