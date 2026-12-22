import { crest, dressIn, el, loadData, renderFlag, renderFooter, renderProblem } from "./dom.js";
import { formatDate, formatShortDate, kickoffInIndia, matchId, ordinal } from "./format.js";

const app = document.getElementById("app");
const RESULTS = { W: "Won", D: "Drew", L: "Lost" };
const SIDES = ["home", "away"];

const number = (value, digits = 1) => Number(value).toFixed(digits);
const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;

// ---------------------------------------------------------------- Layout helpers

function section(id, title, note, ...content) {
  const node = el("section", "part", el("div", "part-head", el("h2", null, title), note ? el("p", null, note) : null), ...content);
  node.id = id;
  return node;
}

/** The same thing for both teams, side by side; stacked on a phone. */
function bothTeams(names, render) {
  return el("div", "sides", ...SIDES.map((side, i) => {
    const column = el("div", `side side--${side}`, el("h3", "side-name", crest(names[i]), names[i]));
    column.append(...[render(i, side)].flat().filter(Boolean));
    return column;
  }));
}

/** Details that support a sentence, one step away. */
const evidence = (text) => (text ? el("p", "evidence", text) : null);

// ---------------------------------------------------------------- Top of the page

function renderTop(league, fixture, plan) {
  const { home, away, prob } = fixture.likely_score;
  const kickoff = kickoffInIndia(league.code, fixture.date, fixture.time);
  const others = (fixture.top_scores ?? []).filter((s) => s.home !== home || s.away !== away)
    .map((s) => `${s.home}–${s.away} (${Math.round(s.prob * 100)}%)`);
  return el("div", "top",
    el("div", "top-inner",
      renderFlag(fixture, { large: true }),
      el("div", "top-score",
        el("p", "top-when", `${league.name}, ${formatDate(kickoff.date).replace(/ \d{4}$/, "")}${kickoff.time ? `, ${kickoff.time} IST` : ""}`),
        el("h1", "visually-hidden", `${fixture.home} v ${fixture.away}`),
        el("p", "score", el("span", "visually-hidden", "Likely score "), `${home}–${away}`),
        el("p", "score-note", `Likely score, a ${Math.round(prob * 100)}% chance.`),
        others.length ? el("p", "score-note", `Also possible: ${others.join(", ")}.`) : null)),
    plan?.headline ? el("p", "headline", plan.headline) : null);
}

function renderContents(parts) {
  const nav = el("nav", "contents");
  nav.setAttribute("aria-label", "On this page");
  nav.append(...parts.map((part) => {
    const link = el("a", null, part.querySelector("h2").textContent);
    link.href = `#${part.id}`;
    return link;
  }));
  return nav;
}

// ---------------------------------------------------------------- What to do

function renderPlan(plan) {
  return section("tactics", "What each side should do", "The numbers are facts. Turning them into tactics is our judgement.",
    bothTeams(plan.teams.map((team) => team.name), (i) => {
      const { tactics, plan: reasons } = plan.teams[i];
      const points = reasons.map((point) => el("li", null, el("h4", null, point.title), el("p", null, point.text), evidence(point.evidence)));
      if (!tactics) {
        return points.length ? el("ol", "points", ...points) : el("p", "none", "Nothing in the numbers stands out enough to advise on.");
      }
      const { approach, instructions } = tactics;
      return [
        el("p", "approach", approach.name),
        el("p", null, approach.text),
        el("dl", "orders", ...instructions.flatMap((order) => [
          el("dt", null, order.phase),
          el("dd", null, el("p", "order", order.do), el("p", "because", order.because)),
        ])),
        points.length ? el("details", "reasons", el("summary", null, "The numbers behind this"), el("ol", "points", ...points)) : null,
      ];
    }));
}

// ---------------------------------------------------------------- Who should play

/** Players by line, goalkeeper first, each line from left to right. */
function linesOf(players) {
  const lines = new Map();
  for (const player of players) {
    lines.set(player.line, [...(lines.get(player.line) ?? []), player]);
  }
  return [...lines.keys()].sort((a, b) => a - b).map((line) => lines.get(line).sort((a, b) => a.slot - b.slot));
}

/** Surname, with an initial only when two players in the eleven share it. */
function shortNames(players) {
  const last = (name) => name.replace(/^(\p{L}\.\s*)+/u, "") || name;
  const uses = players.reduce((count, p) => count.set(last(p.name), (count.get(last(p.name)) ?? 0) + 1), new Map());
  return new Map(players.map((p) => [p, uses.get(last(p.name)) > 1 ? p.name : last(p.name)]));
}

function renderHalf(team, side) {
  const names = shortNames(team.players);
  const half = el("div", `half half--${side}`);
  half.append(...linesOf(team.players).map((line) => el("ul", "line", ...line.map((player) => {
    const unsure = player.starts * 2 < player.of;
    const dot = el("span", "dot");
    dot.setAttribute("aria-hidden", "true");
    return el("li", unsure ? "player player--unsure" : "player", dot, el("span", "player-name", names.get(player)),
      el("span", "visually-hidden", `, started ${player.starts} of ${player.of}`));
  }))));
  return half;
}

function renderLineupNotes(team) {
  if (!team) {
    return el("p", "none", "No recent lineups downloaded for this team yet, so none is guessed.");
  }
  const of = team.players[0].of;
  const sure = team.players.filter((p) => p.starts === p.of).length;
  return [
    el("p", "shape", team.formation),
    el("p", null, `${sure} of these eleven started ${of === 1 ? "the only match" : `all of the last ${of} matches`} we have, the latest on ${formatDate(team.matches[0].date).replace(/^\w+ | \d{4}$/g, "")}.` +
      (team.confidence === "low" ? " That is too little to be sure of much." : "")),
    ...team.advice.map((tip) => el("div", "tip", el("h4", null, tip.title), el("p", null, tip.text), evidence(tip.evidence))),
    team.contests.length ? el("div", "tip", el("h4", null, "Close calls"), el("ul", "plain", ...team.contests.map((c) =>
      el("li", null, `${c.pick} (${plural(c.pick_starts, "start")}) ahead of ${c.other} (${c.other_starts})`)))) : null,
    team.absent.length ? el("div", "tip", el("h4", null, "Probably missing"), el("ul", "plain", ...team.absent.map((p) =>
      el("li", null, `${p.name}: ${p.reason}`)))) : null,
  ];
}

function renderLineups(fixture, teams) {
  const names = [fixture.home, fixture.away];
  const pitch = teams.some(Boolean) ? el("div", "pitch", ...SIDES.map((side, i) => (teams[i] ? renderHalf(teams[i], side)
    : el("div", `half half--${side} half--empty`, el("p", null, `No ${names[i]} lineup yet`))))) : null;
  return section("lineups", "Who should play", "Our pick from recent lineups, not team news. A hollow dot marks a player who started fewer than half of them.",
    pitch, bothTeams(names, (i) => renderLineupNotes(teams[i])));
}

// ---------------------------------------------------------------- What went wrong

function renderProblems(plan) {
  return section("wrong", "What has been going wrong", "Problems that came back more than once in each team's last ten matches.",
    bothTeams(plan.teams.map((team) => team.name), (i) => {
      const { problems, beaten_by: beaten } = plan.teams[i];
      return [
        ...problems.map((p) => el("div", "tip", el("h4", null, p.title), el("p", null, p.text), evidence(p.evidence))),
        problems.length ? null : el("p", "none", "No problem has come back often enough to call it a pattern."),
        beaten ? el("div", "tip", el("h4", null, "How opponents have stopped them"), el("p", null, beaten.text), evidence(beaten.evidence)) : null,
      ];
    }));
}

/** One past match: what the score was, what the chances were worth, and why. */
function renderPastMatch(match, scale) {
  const bar = (value, kind) => {
    const node = el("span", `xg xg--${kind}`);
    node.style.setProperty("--size", Math.min(value / scale, 1));
    return el("span", "xg-row", node, el("span", "xg-value", number(value)));
  };
  const hasXg = match.xg_for !== null && match.xg_for !== undefined && match.xg_against !== null && match.xg_against !== undefined;
  const bars = hasXg ? el("div", "xgs", bar(match.xg_for, "for"), bar(match.xg_against, "against")) : null;
  bars?.setAttribute("role", "img");
  bars?.setAttribute("aria-label", `Expected goals ${number(match.xg_for)} for, ${number(match.xg_against)} against`);
  return el("li", `past past--${match.result}`,
    el("div", "past-score", el("strong", null, `${match.goals_for}–${match.goals_against}`), el("span", null, RESULTS[match.result])),
    el("div", "past-text",
      el("p", "past-title", el("strong", null, match.verdict ?? RESULTS[match.result]),
        ` ${match.venue === "H" ? "v" : "at"} ${match.opponent}, ${formatShortDate(match.date).replace(/ \d+$/, "")}`),
      match.why ? el("p", null, match.why) : null),
    bars);
}

function renderLastTen(fixture, plan) {
  const lists = plan ? plan.teams.map((team) => team.last_matches) : SIDES.map((side) => fixture.form[side]);
  const all = lists.flat().flatMap((m) => [m.xg_for ?? 0, m.xg_against ?? 0]);
  const scale = Math.max(2, ...all);
  return section("last-ten", "The last ten matches", plan
    ? "The team's score comes first. Bars show what the chances were worth in expected goals: theirs in colour, the opponent's in grey."
    : "The team's score comes first.",
    bothTeams([fixture.home, fixture.away], (i) => lists[i].length
      ? el("ol", "past-list", ...lists[i].map((match) => renderPastMatch(match, scale)))
      : el("p", "none", "No recent matches in our data.")));
}

// ---------------------------------------------------------------- Where they differ, and the score

/** Both teams on one line from best to worst in the league. */
function renderDuels(plan, names) {
  const rows = plan.duels.map((duel) => {
    const track = el("div", "track", ...SIDES.map((side) => {
      const dot = el("span", `mark mark--${side}`);
      dot.style.setProperty("--place", (duel[side].rank - 1) / Math.max(duel[side].of - 1, 1));
      return dot;
    }));
    track.setAttribute("aria-hidden", "true");
    const value = (side) => el("td", `duel-value duel-value--${side}`, el("strong", null, ordinal(duel[side].rank)), el("span", null, ` ${number(duel[side].value)}`));
    const head = el("th", null, duel.label);
    head.scope = "row";
    return el("tr", null, head, value("home"), el("td", "duel-track", track), value("away"));
  });
  const heading = (text, className) => {
    const node = el("th", className, text);
    node.scope = "col";
    return node;
  };
  return section("compare", "Where the two meet", "League rank for each measure, best on the left, with the number per match beside it.",
    el("table", "duels", el("thead", null, el("tr", null, heading("Measure"), heading(names[0]), heading("Best to worst", "duel-track"), heading(names[1]))),
      el("tbody", null, ...rows)));
}

function formSentence(name, effect) {
  if (!effect?.matches) {
    return `We have no recent matches for ${name}, so form does not move its forecast.`;
  }
  const compare = (real, expected) => {
    const gap = real - expected;
    return Math.abs(gap) < 1 ? "about what was expected" : `${number(Math.abs(gap))} ${gap > 0 ? "more" : "fewer"} than expected`;
  };
  return `${name} scored ${effect.goals_for} in their last ${effect.matches}, ${compare(effect.goals_for, effect.expected_for)}, ` +
    `and let in ${effect.goals_against}, ${compare(effect.goals_against, effect.expected_against)}.`;
}

function renderWhy(fixture) {
  const { form_effect: effect, expected_goals: goals } = fixture;
  const text = [el("p", null, `Our model expects about ${number(goals.home)} goals for ${fixture.home} and ${number(goals.away)} for ${fixture.away}. ` +
    "It rates every team's attack and defence from years of results, counting recent ones most.")];
  if (effect) {
    text.push(el("p", null, `${formSentence(fixture.home, effect.home)} ${formSentence(fixture.away, effect.away)}`),
      el("p", null, `Without those last ten matches it would have been ${number(effect.without.home, 2)} and ${number(effect.without.away, 2)}, instead of ${number(goals.home, 2)} and ${number(goals.away, 2)}. ` +
        "Form moves the forecast only a little, because in past seasons bigger adjustments made it worse."));
  }
  text.push(el("p", null, "Lineups shape the advice above but not the score: we have too few of them to prove they would improve it."));
  const meetings = fixture.head_to_head ?? [];
  return section("why", "Why this score", null, el("div", "prose", ...text),
    meetings.length ? el("div", "prose", el("h3", null, "Last meetings"), el("ul", "plain meetings", ...meetings.map((m) =>
      el("li", null, `${m.home} ${m.home_goals}–${m.away_goals} ${m.away}, ${formatShortDate(m.date)}`)))) : null);
}

// ---------------------------------------------------------------- Putting it together

function renderMatchPage(league, fixture, plan, lineup) {
  document.title = `${fixture.home} v ${fixture.away} · Arbiter`;
  document.getElementById("back").href = `index.html#${league.code}`;
  document.getElementById("back").textContent = `All ${league.name} matches`;
  const names = [fixture.home, fixture.away];
  const lineups = SIDES.map((side) => lineup?.teams.find((team) => team?.side === side && team.players?.length === 11) ?? null);
  const parts = [
    plan ? renderPlan(plan) : null,
    renderLineups(fixture, lineups),
    plan ? renderProblems(plan) : null,
    renderLastTen(fixture, plan),
    plan?.duels.length ? renderDuels(plan, names) : null,
    renderWhy(fixture),
  ].filter(Boolean);
  const page = dressIn(el("article", "match"), ...names);
  page.append(renderTop(league, fixture, plan), renderContents(parts), el("div", "page", ...parts));
  app.replaceChildren(page);
  if (location.hash) {
    document.getElementById(location.hash.slice(1))?.scrollIntoView();
  }
}

async function start() {
  renderFooter(document.getElementById("footer"));
  try {
    const [data, gameplans, lineups] = await Promise.all([loadData("predictions"),
      loadData("gameplans", { optional: true }), loadData("lineups", { optional: true })]);
    const wanted = new URLSearchParams(location.search).get("m");
    for (const league of data.leagues) {
      const fixture = league.fixtures.find((f) => matchId(league.code, f.home, f.away) === wanted);
      if (fixture) {
        renderMatchPage(league, fixture, gameplans?.plans.find((p) => p.id === wanted), lineups?.lineups.find((l) => l.id === wanted));
        return;
      }
    }
    app.replaceChildren(el("div", "status page", el("h1", null, "This match is not on the list"),
      el("p", null, "It has probably been played already, or the link is wrong. Upcoming matches are on the front page.")));
  } catch (error) {
    console.error(error);
    app.replaceChildren(renderProblem("The match could not be loaded. Check your connection and try again."));
  }
}

start();
