import assert from "node:assert/strict";
import test from "node:test";

import { compareBrier, formatDate, groupByDate, roundPercents } from "../site/format.js";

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
