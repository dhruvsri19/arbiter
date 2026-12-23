import { renderBoard } from "./board.js";
import { renderLastTen, renderScoreMap } from "./charts.js";
import { crest, dressIn, el, loadData, renderFlag, renderFooter, renderProblem } from "./dom.js";
import { formatDate, formatShortDate, kickoffInIndia, ordinal } from "./format.js";

const app = document.getElementById("app");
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

/** "a Newcastle win", "an Everton win". */
const winFor = (name) => `${/^[AEIOUÁ]/.test(name) ? "an" : "a"} ${name} win`;

/** Share the page, or copy its address where sharing is not built in. */
function renderShare(title) {
  const button = el("button", "share", "Share this match");
  button.type = "button";
  button.addEventListener("click", async () => {
    const url = location.href.split("#")[0];
    try {
      if (navigator.share) {
        await navigator.share({ title, url });
      } else {
        await navigator.clipboard.writeText(url);
        button.textContent = "Link copied";
      }
    } catch (error) {
      if (error.name !== "AbortError") { // closing the share sheet is not a failure
        button.textContent = "Copy the address above";
      }
    }
  });
  return button;
}

function renderTop(league, fixture, plan) {
  const { home, away, prob } = fixture.likely_score;
  const kickoff = kickoffInIndia(league.code, fixture.date, fixture.time);
  const percent = (chance) => `${Math.round(chance * 100)}%`;
  const result = home === away ? "a draw" : winFor(home > away ? fixture.home : fixture.away);
  const single = fixture.top_scores?.[0];
  const differs = single && (single.home !== home || single.away !== away);
  return el("div", "top",
    el("div", "top-inner",
      renderFlag(fixture, { large: true }),
      el("div", "top-score",
        el("p", "top-when", `${league.name}, ${formatDate(kickoff.date).replace(/ \d{4}$/, "")}${kickoff.time ? `, ${kickoff.time} IST` : ""}`),
        el("h1", "visually-hidden", `${fixture.home} v ${fixture.away}`),
        el("p", "score", el("span", "visually-hidden", "Likely score "), `${home}–${away}`),
        el("p", "score-note", differs
          ? `The likeliest result is ${result}, and this is its likeliest score (${percent(prob)}). As a single score, ${single.home}–${single.away} is ${
            percent(single.prob) === percent(prob) ? "about as likely" : `likelier (${percent(single.prob)})`}.`
          : `The likeliest score, with a ${percent(prob)} chance.`),
        renderShare(`${fixture.home} ${home}–${away} ${fixture.away}? The game plan for both sides`))),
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

// ---------------------------------------------------------------- The board, and every instruction

function renderBoardSection(names, teams, plan) {
  const tactics = SIDES.map((side, i) => plan?.teams[i].tactics ?? null);
  return section("board", "The game plan", "Pick a moment and both teams move. The numbers behind it are facts; turning them into tactics is our judgement.",
    renderBoard(names, teams, tactics));
}

const REASONS_SHOWN = 2; // the strongest; the rest are one tap away

function renderReasons(plan) {
  const item = (title, text, proof) => el("li", null, el("h4", null, title), el("p", null, text), evidence(proof));
  return section("reasons", "Why these tactics", "The two strongest reasons for each side.", bothTeams(plan.teams.map((team) => team.name), (i) => {
    const { tactics, plan: reasons } = plan.teams[i];
    const extra = tactics?.instructions.filter(({ phase }) => phase === "Corners" || phase === "First half") ?? [];
    const items = [...reasons.map((point) => item(point.title, point.text, point.evidence)),
      ...extra.map((order) => item(order.do, order.because, order.evidence))];
    if (!items.length) {
      return el("p", "none", "Nothing in the numbers stands out enough to advise on.");
    }
    const rest = items.slice(REASONS_SHOWN);
    return [el("ol", "points", ...items.slice(0, REASONS_SHOWN)),
      rest.length ? el("details", null, el("summary", null, rest.length === 1 ? "One more reason" : `${rest.length} more reasons`), el("ol", "points", ...rest)) : null];
  }));
}

// ---------------------------------------------------------------- Who should play

const NEWS = { out: "Out", doubt: "Doubt", back: "Back" };

/** Injuries, bans and returns, with the match the list was made for. */
function renderNews(team) {
  if (!team.news?.length) {
    return el("div", "tip", el("h4", null, "Team news"), el("p", null, team.news_as_of
      ? `Nobody was listed as injured or suspended for the match on ${formatShortDate(team.news_as_of)}.` : "No injury list for this team yet, so someone here may be unavailable."));
  }
  return el("div", "tip", el("h4", null, "Team news"),
    el("ul", "news", ...team.news.map((item) => el("li", null, el("span", `tag tag--${item.status}`, NEWS[item.status] ?? item.status), el("span", null, item.text)))),
    team.news_as_of ? evidence(`From the list for the match on ${formatShortDate(team.news_as_of)}. News since then is not in it.`) : null);
}

function renderLineupNotes(team) {
  if (!team) {
    return el("p", "none", "No recent lineups downloaded for this team yet, so none is guessed.");
  }
  const of = team.players[0].of;
  const inNews = new Set((team.news ?? []).map((item) => item.name));
  const missing = team.absent.filter((p) => !inNews.has(p.name));
  const sure = team.players.filter((p) => p.starts === p.of).length;
  return [
    el("p", "shape", team.formation),
    el("p", null, `${sure} of these eleven started ${of === 1 ? "the only match" : `all of the last ${of} matches`} we have, the latest on ${formatDate(team.matches[0].date).replace(/^\w+ | \d{4}$/g, "")}.` +
      (team.confidence === "low" ? " That is too little to be sure of much." : "")),
    renderNews(team),
    ...team.advice.map((tip) => el("div", "tip", el("h4", null, tip.title), el("p", null, tip.text), evidence(tip.evidence))),
    team.contests.length ? el("div", "tip", el("h4", null, "Close calls"), el("ul", "plain", ...team.contests.map((c) =>
      el("li", null, `${c.pick} (${plural(c.pick_starts, "start")}) ahead of ${c.other} (${c.other_starts})`)))) : null,
    missing.length ? el("div", "tip", el("h4", null, "Probably missing"), el("ul", "plain", ...missing.map((p) =>
      el("li", null, `${p.name}: ${p.reason.replace(/\d{4}-\d{2}-\d{2}/g, formatShortDate)}`)))) : null,
  ];
}

function renderLineups(names, teams) {
  return section("lineups", "Who should play", "Our pick from recent line-ups and the latest injury list we have. On the board, a question mark means a doubt: an injury, or fewer than half of the recent starts.",
    bothTeams(names, (i) => renderLineupNotes(teams[i])));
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

function renderPast(fixture, plan) {
  const lists = plan ? plan.teams.map((team) => team.last_matches) : SIDES.map((side) => fixture.form[side]);
  return section("last-ten", "The last ten matches", "Tap a match to see what decided it.",
    bothTeams([fixture.home, fixture.away], (i, side) => lists[i].length
      ? [plan?.teams[i].last_matches_label ? el("p", "which", plan.teams[i].last_matches_label) : null, ...renderLastTen(fixture[side], lists[i])]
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
    const value = (side) => el("td", `duel-value duel-value--${side}`, el("strong", null, ordinal(duel[side].rank)), el("span", null, duel.key === "shot_share" ? ` ${Math.round(duel[side].value * 100)}%` : ` ${number(duel[side].value)}`));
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

function formSentence(name, effect, today) {
  if (!effect?.matches) {
    return `We have no recent matches for ${name}, so form does not move its forecast.`;
  }
  const compare = (real, expected) => {
    const gap = real - expected;
    return Math.abs(gap) < 1 ? "about what was expected" : `${number(Math.abs(gap))} ${gap > 0 ? "more" : "fewer"} than expected`;
  };
  // Ten matches can reach back past this season for a club with few results in our data.
  const old = effect.since && Date.parse(today) - Date.parse(effect.since) > 250 * 24 * 3600 * 1000;
  return `${name} scored ${effect.goals_for} in the last ${effect.matches} matches we have${old ? ` (the first from ${formatShortDate(effect.since)}, as we lack results from their own league)` : ""}, ${compare(effect.goals_for, effect.expected_for)}, ` +
    `and let in ${effect.goals_against}, ${compare(effect.goals_against, effect.expected_against)}.`;
}

function renderWhy(fixture) {
  const { form_effect: effect, expected_goals: goals } = fixture;
  const text = [el("p", null, `Our model expects about ${number(goals.home)} goals for ${fixture.home} and ${number(goals.away)} for ${fixture.away}. ` +
    "It rates every team's attack and defence from years of results, counting recent ones most.")];
  if (effect) {
    text.push(el("p", null, `${formSentence(fixture.home, effect.home, fixture.date)} ${formSentence(fixture.away, effect.away, fixture.date)}`),
      el("p", null, `Without those last ten matches it would have been ${number(effect.without.home, 2)} and ${number(effect.without.away, 2)}, instead of ${number(goals.home, 2)} and ${number(goals.away, 2)}. ` +
        "Form moves the forecast only a little, because in past seasons bigger adjustments made it worse."));
  }
  text.push(el("p", null, "Lineups shape the advice above but not the score: we have too few of them to prove they would improve it."));
  const meetings = fixture.head_to_head ?? [];
  return section("why", "Why this score", null, el("div", "why", el("div", "prose", ...text), renderScoreMap(fixture)),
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
    renderBoardSection(names, lineups, plan),
    plan ? renderProblems(plan) : null,
    renderPast(fixture, plan),
    renderLineups(names, lineups),
    plan ? renderReasons(plan) : null,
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
    const id = document.documentElement.dataset.match ?? new URLSearchParams(location.search).get("m") ?? "";
    // Only a plain file name: an address must not be able to point elsewhere.
    const match = /^[\p{L}\p{M}\d_-]+$/u.test(id) ? await loadData(`matches/${encodeURIComponent(id)}`) : null;
    if (match) {
      renderMatchPage(match.league, match.fixture, match.plan, match.lineup);
      return;
    }
    app.replaceChildren(el("div", "status page", el("h1", null, "This match is not on the list"),
      el("p", null, "It has probably been played already, or the link is wrong. Upcoming matches are on the front page.")));
  } catch (error) {
    console.error(error);
    app.replaceChildren(renderProblem("The match could not be loaded. Check your connection and try again."));
  }
}

start();
