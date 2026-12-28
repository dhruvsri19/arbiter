import assert from "node:assert/strict";
import test from "node:test";
import { hasStarted, leagueToOpen, matchesOf, matchesSearch, openingLabel, savedTeams, saveTeams, teamsByLeague } from "../site/favourites.js";
import { TEAM_ALIASES, TEAM_CRESTS } from "../site/teams.js";

const match = (home, away, date = "2026-12-26", time = "20:30") => ({ home, away, date, time, kickoff: { date, time } });
const leagues = [
  { code: "E0", name: "Premier League", fixtures: [match("Leeds", "Arsenal"), match("Arsenal", "Hull")] },
  { code: "SP1", name: "La Liga", fixtures: [match("Barcelona", "Alavés")] },
  { code: "CL", name: "Champions League", fixtures: [match("Arsenal", "Bodø/Glimt")] },
];

test("a team is found without accents, by any word or by another name", () => {
  for (const [name, typed] of [["Atlético Madrid", "atletico"], ["Real Madrid", "madrid"], ["Bodø/Glimt", "glimt"], ["Bodø/Glimt", "bodo"],
    ["Man Utd", "Manchester U"], ["Tottenham", "spurs"], ["Barcelona", "barca"], ["Arsenal", " ARS "], ["Arsenal", ""],
    ["Man Utd", "man united"], ["Leeds", "Leeds Utd"], ["Brighton", "Brighton & Hove Albion"], ["Atlético Madrid", "Atletico de Madrid"], ["PSG", "paris sg"],
    ["Roma", "AS Roma"], ["Porto", "FC Porto"], ["AEK", "AEK Athens"], ["Nottingham Forest", "Nott'm Forest"], ["Arsenal", "Arsenal FC"], ["Aston Villa", "as"]]) {
    assert.ok(matchesSearch(name, typed), `${typed} -> ${name}`);
  }
  assert.ok(!matchesSearch("Arsenal", "senal"));
  assert.ok(!matchesSearch("Arsenal", ".*"), "signs are not a pattern");
  assert.ok(!matchesSearch("Man City", "man united"));
});

test("every other name belongs to a team we have", () => {
  assert.deepEqual(Object.keys(TEAM_ALIASES).filter((name) => !Object.hasOwn(TEAM_CRESTS, name)), []);
});

test("the list has every team once, in order", () => {
  assert.deepEqual(teamsByLeague(leagues), [
    { title: "Premier League", teams: ["Arsenal", "Hull", "Leeds"] },
    { title: "La Liga", teams: ["Alavés", "Barcelona"] },
    { title: "Champions League", teams: ["Bodø/Glimt"] },
  ]);
});

test("the site opens with the first league a favourite plays in", () => {
  const open = (names, now = 0) => leagueToOpen(leagues, names, now).code;
  assert.equal(open(["Barcelona"]), "SP1");
  assert.equal(open(["Bodø/Glimt", "Arsenal"]), "E0");
  assert.equal(open([]), "E0");
  assert.equal(open(["Relegated FC"]), "E0");
  const later = [leagues[0], { ...leagues[2], fixtures: [match("Arsenal", "Roma", "2027-01-20")] }];
  assert.equal(leagueToOpen(later, ["Arsenal"], Date.parse("2027-01-06T00:00:00Z")).code, "CL", "the league match is over");
});

test("only the favourites' matches still to come are shown, in order", () => {
  const all = [match("Leeds", "Arsenal"), match("Hull", "Everton"), match("Arsenal", "Hull", "2026-12-30", null)];
  const at = (time) => Date.parse(`${time}+05:30`);
  assert.deepEqual(matchesOf(["Arsenal"], all, at("2026-12-26T21:00:00")), [all[0], all[2]], "being played");
  assert.deepEqual(matchesOf(["Arsenal"], all, at("2026-12-27T00:00:00")), [all[2]], "over");
  assert.deepEqual(matchesOf([], all, 0), []);
});

test("a match has started from its kickoff in Indian time, or after its day when the time is unknown", () => {
  const at = (time) => Date.parse(`${time}+05:30`);
  assert.equal(hasStarted({ date: "2026-12-30", time: "01:00" }, at("2026-12-30T00:59:00")), false);
  assert.equal(hasStarted({ date: "2026-12-30", time: "01:00" }, at("2026-12-30T01:00:00")), true);
  assert.equal(hasStarted({ date: "2026-12-30", time: null }, at("2026-12-30T22:00:00")), false);
  assert.equal(hasStarted({ date: "2026-12-30", time: null }, at("2026-12-31T00:00:00")), true);
});

test("the opening says whose match it is", () => {
  assert.equal(openingLabel(match("Leeds", "Arsenal"), ["Arsenal"], 0), "Next for Arsenal");
  assert.equal(openingLabel(match("Leeds", "Arsenal"), ["Arsenal", "Leeds"], 0), "Your teams meet");
  assert.equal(openingLabel(match("Leeds", "Arsenal"), ["Arsenal"], Date.parse("2026-12-26T21:00:00+05:30")), "Arsenal have kicked off");
});

test("the choice is remembered, also as an empty one, and survives broken or blocked storage", () => {
  const box = new Map();
  globalThis.localStorage = { getItem: (key) => box.get(key) ?? null, setItem: (key, value) => box.set(key, value) };
  assert.equal(savedTeams(), null, "a new visitor");
  box.set("arbiter.teams", "{broken");
  assert.equal(savedTeams(), null);
  box.set("arbiter.teams", '["Arsenal", 7]');
  assert.deepEqual(savedTeams(), ["Arsenal"]);
  saveTeams([]);
  assert.deepEqual(savedTeams(), []);
  globalThis.localStorage = { getItem: () => '["Arsenal"]', setItem() { throw new Error("full"); } };
  saveTeams(["Hull"]);
  assert.deepEqual(savedTeams(), ["Hull"], "a full storage must not bring the old choice back");
  globalThis.localStorage = { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); } };
  saveTeams(["Leeds"]);
  assert.deepEqual(savedTeams(), ["Leeds"], "for this visit");
  delete globalThis.localStorage;
});
