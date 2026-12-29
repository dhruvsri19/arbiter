import assert from "node:assert/strict";
import { test } from "node:test";
import { OneStep } from "../site/onestep.js";

/** Plays movements [time, delta] and returns the steps made. */
const play = (moves, scroll = new OneStep()) => moves.flatMap(([time, delta]) => {
  const way = scroll.wheel(delta, time);
  if (way) scroll.took(time);
  return way ? [way] : [];
});
/** A flick on a trackpad: up to its peak in 60 ms, then running out. */
const flick = (start, peak, ms = 1600) => Array.from({ length: ms / 16 }, (_, i) => [start + i * 16, Math.sign(peak) * Math.max(1, Math.round(Math.abs(peak) * (i < 4 ? (i + 1) / 4 : Math.exp(-(i - 4) / 20))))]);

test("a flick of any force is one step", () => { for (const peak of [6, 30, 120, 400, 1500, -30, -1500]) assert.deepEqual(play(flick(0, peak, 2400)), [Math.sign(peak)], `peak ${peak}`); });
test("a slow drag that ends in a flick is one step", () => { assert.deepEqual(play([...Array.from({ length: 60 }, (_, i) => [i * 16, 5]), ...flick(960, 300)]), [1]); });
test("a hard spin of a mouse wheel is one step", () => { assert.deepEqual(play(Array.from({ length: 40 }, (_, i) => [i * 25, 120])), [1]); });
test("notches with a pause between them are a step each", () => { assert.deepEqual(play([[0, 100], [700, 100], [1400, -100]]), [1, 1, -1]); });
test("a second flick counts while the first still runs out", () => { assert.deepEqual(play([...flick(0, 200, 900), ...flick(900, 200)]), [1, 1]); });
test("a second flick right after the first does not skip a match", () => { assert.deepEqual(play([...flick(0, 200, 400), ...flick(400, 200)]), [1]); });
test("turning back is a scroll of its own", () => { assert.deepEqual(play([...flick(0, 200, 800), ...flick(800, -200)]), [1, -1]); });
test("the small notch of a slow wheel on a Mac is enough", () => { assert.deepEqual(play([[0, 4], [900, 4]]), [1, 1]); });
test("a busy browser that joins movements makes no extra step", () => {
  for (const joined of [2, 3, 5]) for (let at = 8; at < 90; at += 1) {
    const moves = flick(0, 400), sum = moves.slice(at, at + joined).reduce((n, [, d]) => n + d, 0);
    moves.splice(at, joined, [moves[Math.min(at + joined - 1, moves.length - 1)][0], sum]);
    assert.deepEqual(play(moves), [1], `${joined} joined at ${at}`);
  }
});
test("a wheel turned evenly for long goes on, but shows every match", () => { assert.deepEqual(play(Array.from({ length: 40 }, (_, i) => [i * 120, 100])).length, 4); });
