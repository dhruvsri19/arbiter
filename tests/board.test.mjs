import assert from "node:assert/strict";
import test from "node:test";

import { linesOf, placeLabels, placesFor, shortNames, situationsFor, spreadOut } from "../site/board.js";
import { firstToShow, sideBySide } from "../site/charts.js";

const player = (name, line, slot) => ({ name, line, slot, starts: 1, of: 1 });
const eleven = [player("K. Keeper", 1, 1),
  ...["A", "B", "C", "D"].map((n, i) => player(`${n}. Back${n}`, 2, i + 1)),
  ...["E", "F", "G"].map((n, i) => player(`${n}. Mid${n}`, 3, i + 1)),
  ...["H", "I", "J"].map((n, i) => player(`${n}. Front${n}`, 4, i + 1))];

test("lines run from the keeper forward, and left to right", () => {
  assert.deepEqual(linesOf([...eleven].reverse()).map((line) => line.length), [1, 4, 3, 3]);
  assert.equal(linesOf([...eleven].reverse())[1][0].name, "A. BackA");
});

test("a board sets how high and how compact the team stands", () => {
  const places = [...placesFor(eleven, { line: 20, length: 30, width: 60 }).values()];
  assert.equal(places.length, 11);
  assert.equal(places[1].along, 20);
  assert.equal(Math.max(...places.map((p) => p.along)), 50);
  assert.ok(places[1].across < places[4].across); // the left back is on the left
});

test("without a board both teams stay in their own half", () => {
  assert.ok([...placesFor(eleven, null).values()].every((p) => p.along < 50));
});

test("dots never overlap, even when all start on one spot", () => {
  const dots = spreadOut(Array.from({ length: 22 }, (_, i) => ({ x: 50 + (i % 3) / 10, y: 30 + (i % 5) / 10 })));
  for (let i = 0; i < dots.length; i += 1) {
    for (let j = i + 1; j < dots.length; j += 1) {
      assert.ok(Math.hypot(dots[i].x - dots[j].x, dots[i].y - dots[j].y) > 4.5);
    }
  }
});

test("names are shortened unless two players would look the same", () => {
  const [a, b, c] = [player("J. Murphy", 1, 1), player("A. Murphy", 1, 2), player("Joelinton", 1, 3)];
  assert.deepEqual([...shortNames([a, b, c]).values()], ["J. Murphy", "A. Murphy", "Joelinton"]);
});

test("each situation pairs one side's phase with the other's", () => {
  const tactics = (name) => ({ instructions: ["With the ball", "Without the ball", "If ahead", "If behind"].map((phase) => ({ phase, do: `${name} ${phase}` })) });
  const found = situationsFor(["X", "Y"], [tactics("X"), tactics("Y")]);
  assert.deepEqual(found.map((s) => s.label), ["X on the ball", "Y on the ball", "X ahead", "Y ahead"]);
  assert.deepEqual(found[0].orders.map((o) => o.do), ["X With the ball", "Y Without the ball"]);
  assert.deepEqual(situationsFor(["X", "Y"], [null, null]), []);
});

test("the last-ten chart opens on the latest match that was not won", () => {
  assert.equal(firstToShow([{ result: "W" }, { result: "D" }, { result: "L" }]), 1);
  assert.equal(firstToShow([{ result: "W" }]), 0);
});

test("an all-out plan takes the full-backs forward and leaves the centre-backs", () => {
  const places = [...placesFor(eleven, { line: 40, length: 40, width: 80, forward: 6 }).values()];
  assert.deepEqual([places[1].along > 40, places[2].along, places[3].along, places[4].along > 40], [true, 40, 40, true]);
});

test("names go below, then above, then sideways, and never overlap", () => {
  const at = (x, y) => ({ x, y, width: 60 });
  assert.deepEqual(placeLabels([at(100, 100), at(130, 102), at(300, 100)]).map(({ up }) => up), [false, true, false]);
  assert.notEqual(placeLabels([at(100, 100), at(120, 100), at(140, 100)])[2].slide, 0);
});

test("names stay on the pitch, and a crowd is sorted out by starting with whoever is stuck", () => {
  const wide = 200;
  const crowd = [40, 90, 140, 60, 120].map((x, i) => ({ x, y: 60 + i * 9, width: 70 }));
  const boxes = placeLabels(crowd, { wide, high: 200 }).map(({ up, slide }, i) => ({ left: crowd[i].x + slide - 35, top: crowd[i].y + (up ? -28 : 13) }));
  boxes.forEach((a, i) => {
    assert.ok(a.left >= 0 && a.left + 70 <= wide);
    boxes.slice(i + 1).forEach((b) => assert.ok(Math.abs(a.left - b.left) >= 70 || Math.abs(a.top - b.top) >= 15));
  });
});

test("side by side sets the same number of both teams next to each other", () => {
  const value = (v) => ({ value: v, rank: 1, of: 20 });
  const rows = sideBySide([
    { key: "home_xg", home: value(1.3), away: value(1.4) }, // home's attack, away's defence
    { key: "away_xg", home: value(1.1), away: value(1.8) }, // home's defence, away's attack
    { key: "shot_share", home: value(0.56), away: value(0.59) },
  ]);
  assert.deepEqual(rows.map((row) => [row.name, row.home.value, row.away.value, row.fewer]), [
    ["Chances created", 1.3, 1.8, false], ["Chances allowed", 1.1, 1.4, true], ["Share of all shots", 0.56, 0.59, false]]);
  assert.deepEqual(sideBySide([]), []);
});

test("a name stays off the other dots when there is room for it", () => {
  const [name] = placeLabels([{ x: 100, y: 100, width: 40 }], { others: [{ x: 100, y: 124 }, { x: 100, y: 76 }] });
  assert.ok(name.beside || Math.abs(name.slide) >= 31);
});
