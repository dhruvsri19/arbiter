import assert from "node:assert/strict";
import test from "node:test";

import {
  actualResultChance,
  compareBrier,
  compareLineupTest,
  formatDate,
  formatFormResult,
  formatGeneratedAt,
  formatShortDate,
  formatVenue,
  groupByDate,
  groupInsights,
  groupPlayersByPosition,
  roundPercents,
} from "../site/format.js";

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
    "Updated Tuesday 22 December 2026 at 09:05 UTC"
  );
  assert.equal(formatGeneratedAt(""), "");
  assert.equal(formatGeneratedAt(null), "");
  assert.equal(formatGeneratedAt("not-a-date"), "Updated not-a-date");
});

test("formatVenue and formatFormResult return clear words", () => {
  assert.equal(formatVenue("H"), "Home");
  assert.equal(formatVenue("A"), "Away");
  assert.equal(formatVenue("N"), "N");

  assert.equal(formatFormResult("W"), "Win");
  assert.equal(formatFormResult("D"), "Draw");
  assert.equal(formatFormResult("L"), "Loss");
  assert.equal(formatFormResult("?"), "?");
});

test("actualResultChance extracts probability for H, D, or A", () => {
  const probs = { home: 0.44, draw: 0.27, away: 0.29 };
  assert.equal(actualResultChance({ probs, result: "H" }), 0.44);
  assert.equal(actualResultChance({ probs, result: "D" }), 0.27);
  assert.equal(actualResultChance({ probs, result: "A" }), 0.29);
  assert.equal(actualResultChance({ probs, result: "X" }), null);
  assert.equal(actualResultChance(null), null);
});

test("groupPlayersByPosition groups in G, D, M, F order and omits empty groups", () => {
  const players = [
    { name: "Fwd", position: "F" },
    { name: "Gk", position: "G" },
    { name: "Mid", position: "M" },
    { name: "Def1", position: "D" },
    { name: "Def2", position: "D" },
  ];
  assert.deepEqual(groupPlayersByPosition(players), [
    { code: "G", label: "Goalkeeper", players: [{ name: "Gk", position: "G" }] },
    {
      code: "D",
      label: "Defenders",
      players: [
        { name: "Def1", position: "D" },
        { name: "Def2", position: "D" },
      ],
    },
    { code: "M", label: "Midfielders", players: [{ name: "Mid", position: "M" }] },
    { code: "F", label: "Forwards", players: [{ name: "Fwd", position: "F" }] },
  ]);
  assert.deepEqual(groupPlayersByPosition([]), []);
});

test("groupInsights orders insights into canonical categories", () => {
  const insights = [
    { kind: "tweak", text: "Tweak" },
    { kind: "strength", text: "Strength" },
    { kind: "weakness", text: "Weakness" },
    { kind: "tactic", text: "Approach" },
    { kind: "misfit", text: "Did not work" },
  ];
  assert.deepEqual(
    groupInsights(insights).map((g) => g.title),
    [
      "Strengths",
      "Weaknesses",
      "What didn't work",
      "Suggested approach",
      "Changes for different situations",
    ]
  );
  assert.deepEqual(groupInsights([]), []);
});

test("compareLineupTest compares averages rounded to one decimal place", () => {
  assert.equal(compareLineupTest(8.9, 8.6), "model");
  assert.equal(compareLineupTest(8.4, 8.7), "same_as_last");
  assert.equal(compareLineupTest(8.54, 8.51), "tied");
});
