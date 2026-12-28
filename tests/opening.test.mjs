import assert from "node:assert/strict";
import test from "node:test";
import { closest, comingMatches, flagsOf, openingSteps } from "../site/opening.js";
import { TEAM_FIELDS } from "../site/teams.js";

const NOW = Date.parse("2026-12-29T02:30:00+05:30");
const match = (home, away, date, time, probs = [0.5, 0.3, 0.2]) =>
  ({ id: `${home}_${away}`, home, away, date, time, probs: { home: probs[0], draw: probs[1], away: probs[2] } });
const league = (code, name, ...fixtures) => ({ code, name, fixtures });

test("matches of all competitions come in order of kickoff in India, without those that have begun", () => {
  const leagues = [
    league("E0", "Premier League", match("Hull", "Leeds", "2026-12-29", "19:30"), match("Everton", "Fulham", "2026-12-28", "21:00"), match("Arsenal", "Chelsea", "2026-12-29", null)),
    league("SP1", "La Liga", match("Elche", "Getafe", "2026-12-29", "18:00"))];
  const coming = comingMatches(leagues, NOW);
  assert.deepEqual(coming.map(({ home }) => home), ["Arsenal", "Elche", "Hull"]); // 29 Dec at an unknown time, 22:30, and 01:00 on the 30th
  assert.deepEqual(coming.map(({ when }) => when), ["Tue 29 Dec, time to come", "Tue 29 Dec, 22:30 IST", "Wed 30 Dec, 01:00 IST"]);
  assert.deepEqual(coming[0].percents, [50, 30, 20]);
  assert.equal(coming[1].league.code, "SP1");
});

test("the closest is looked for among the next ten of a competition only", () => {
  const fixtures = Array.from({ length: 11 }, (_, i) => match(`H${i}`, `A${i}`, `2027-01-${String(i + 1).padStart(2, "0")}`, "15:00", i === 10 ? [0.35, 0.3, 0.35] : i > 3 ? [0.4, 0.3, 0.3] : [0.6, 0.2, 0.2]));
  const coming = comingMatches([league("E0", "Premier League", ...fixtures)], NOW);
  assert.equal(closest(coming, "E0").home, "H4"); // the eleventh is closer, and later ones are as close
  assert.equal(closest(coming, "SP1"), null);
});

test("a favourite's next match opens, and every competition with matches follows", () => {
  const leagues = [
    league("E0", "Premier League", match("Hull", "Leeds", "2026-12-30", "19:30"), match("Arsenal", "Chelsea", "2026-12-31", "19:30", [0.4, 0.2, 0.4])),
    league("SP1", "La Liga"), league("CL", "Champions League", match("Inter", "Arsenal", "2026-12-29", "21:00"))];
  const coming = comingMatches(leagues, NOW);
  const names = (favourites) => openingSteps(coming, leagues, favourites, NOW).map(({ name, match: { home } }) => `${name}: ${home}`);
  assert.deepEqual(names([]), ["Premier League: Arsenal", "Champions League: Inter"]);
  assert.deepEqual(names(["Arsenal"]), ["Arsenal: Inter", "Premier League: Arsenal", "Champions League: Inter"]);
  assert.deepEqual(names(["Leeds", "Chelsea"])[0], "Leeds: Hull");
  assert.deepEqual(names(["Nobody"]).length, 2);
  assert.deepEqual(openingSteps([], leagues, ["Arsenal"], NOW), []);
});

test("two flags never look the same", () => {
  const parts = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const clubs = [...Object.keys(TEAM_FIELDS), "A club we do not know"];
  for (const home of clubs) {
    for (const away of clubs.filter((name) => name !== home)) {
      const [h, a] = flagsOf(home, away).map(parts);
      assert.ok(Math.hypot(...h.map((value, i) => value - a[i])) > 40, `${home} v ${away}`);
    }
  }
  assert.deepEqual(flagsOf("Aston Villa", "Liverpool"), [TEAM_FIELDS["Aston Villa"][0], TEAM_FIELDS.Liverpool[0]]);
});
