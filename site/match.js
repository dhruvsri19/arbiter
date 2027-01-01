import { renderBoard, shortNames } from "./board.js";
import { renderLastTen, renderScoreMap, renderSideBySide } from "./charts.js";
import { crest, diveLink, dressIn, el, glassy, loadData, percentsOf, renderProblem, sheet, spoken, teamAddress } from "./dom.js";
import { enDash, formatDate, formatShortDate, kickoffInIndia } from "./format.js";
import { flagsOf } from "./opening.js";
import { $, goTo, openScene, piece, renderStage, setUpTouch, startScene } from "./scene.js";
import { arrange, openedTabs, openTab } from "./tabs.js";

const app = document.getElementById("app");
const SIDES = ["home", "away"];

const number = (value, digits = 1) => Number(value).toFixed(digits);
const percent = (chance) => `${Math.round(chance * 100)}%`;
const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;
const shortDay = (date) => formatShortDate(date).replace(/ \d+$/, "");

// ---------------------------------------------------------------- Layout helpers

const part = (title, ...content) => sheet(el("section", "part", el("h2", null, title), ...content));

/** One tab on a phone, a run of sections on a wide screen (see tabs.js). */
function panel(id, label, ...parts) {
  const node = el("div", "panel", ...parts);
  node.id = id;
  node.dataset.label = label;
  return node;
}

/** The same thing for both teams, side by side; one above the other on a phone. */
function bothTeams(names, render) {
  return el("div", "sides", ...names.map((name, i) =>
    el("div", "side", el("h3", "club", crest(name), name), ...[render(i, SIDES[i])].flat().filter(Boolean))));
}

/** A finding: what, why it matters, and the numbers behind it in small print. */
const point = (title, text, proof) => el("div", "point", el("h4", null, title), el("p", null, text), proof ? el("p", "quiet", proof) : null);

const more = (label, ...content) => el("details", "more", el("summary", null, label), ...content);

// ---------------------------------------------------------------- Top of the page

/** Share the page, or copy its address where sharing is not built in. */
function renderShare(title) {
  const word = el("span", null, "Share");
  word.setAttribute("aria-live", "polite");
  const button = glassy(el("button", "press share", word), { frost: 0.5 });
  button.type = "button"; button.id = "share";
  button.addEventListener("click", async () => {
    const url = location.href.split("#")[0];
    try {
      if (navigator.share) {
        await navigator.share({ title, url });
      } else {
        await navigator.clipboard.writeText(url);
        word.textContent = "Link copied";
      }
    } catch (error) {
      if (error.name !== "AbortError") { // closing the share sheet is not a failure
        word.textContent = "Copy the address above";
      }
    }
  });
  return button;
}

/** The first screen, as on the starting page: flags, names, the three chances, and the question. */
function renderTop(league, fixture, plan, pages) {
  const percents = percentsOf(fixture), kickoff = kickoffInIndia(league.code, fixture.date, fixture.time);
  const chance = (i, side, word) => piece(side, { name: side === "draw" ? null : fixture[side], value: `${percents[i]}%`, word, share: percents[i], lead: side === "draw" ? null : `for ${fixture[side]} `,
    href: teamAddress(pages[i / 2]), about: pages[i / 2] ? ", the team's season" : null });
  const line = (id, text) => { const node = el("p", null, text); node.id = id; return node; };
  const go = diveLink();
  go.href = "#app";
  go.addEventListener("click", (event) => {
    event.preventDefault();
    openTab("plan");
    const target = $(".page");
    goTo(target.getBoundingClientRect().top + scrollY - 84);
    target.tabIndex = -1; target.focus({ preventScroll: true });
  });
  return renderStage(fixture.home, fixture.away, [chance(0, "home", "to win"), chance(1, "draw", "to draw"), chance(2, "away", "to win")],
    [line("question", plan?.question ?? `Who will win, ${fixture.home} or ${fixture.away}?`),
      plan?.headline ? el("p", "headline", plan.headline) : null,
      line("when", `${league.name}, ${formatDate(kickoff.date).replace(/ \d{4}$/, "")}, ${kickoff.time ? `${kickoff.time} IST` : "time to come"}`)].filter(Boolean),
    [renderShare(enDash(`${fixture.home} v ${fixture.away}: ${plan?.question ?? "the game plan for both sides"}`)), go]);
}

// ---------------------------------------------------------------- Plan

const REASONS_SHOWN = 2; // the strongest; the rest are one tap away

function renderReasons(names, plan) {
  return part("Why these tactics",
    plan.teaser ? el("p", "lead", plan.teaser) : null,
    bothTeams(names, (i) => {
      const { tactics, plan: reasons } = plan.teams[i];
      const extra = tactics?.instructions.filter(({ phase }) => phase === "Corners" || phase === "First half") ?? [];
      const points = [...reasons.map((reason) => point(reason.title, reason.text, reason.evidence)),
        ...extra.map((order) => point(order.do, order.because, order.evidence))];
      if (!points.length) {
        return el("p", "quiet", "Nothing in the numbers stands out enough to advise on.");
      }
      const rest = points.slice(REASONS_SHOWN);
      return [...points.slice(0, REASONS_SHOWN),
        rest.length ? more(rest.length === 1 ? "One more reason" : `${rest.length} more reasons`, ...rest) : null];
    }));
}

function renderPlan(names, teams, plan) {
  const tactics = SIDES.map((side, i) => plan?.teams[i].tactics ?? null);
  return panel("plan", "Plan",
    part("Who does what, and when", renderBoard(names, teams, tactics),
      el("p", "quiet board-note", "Places on the pitch are our suggestion, not where players have stood. The numbers are facts; turning them into tactics is our judgement. " +
        "A question mark is a doubt: an injury, or fewer than half of the recent starts.")),
    plan ? renderReasons(names, plan) : null);
}

// ---------------------------------------------------------------- Likely score

/** "a Newcastle win", "an Everton win". */
const winFor = (name) => `${/^[AEIOUÁ]/.test(name) ? "an" : "a"} ${name} win`;

function scoreNote(fixture) {
  const { home, away, prob } = fixture.likely_score;
  const result = home === away ? "a draw" : winFor(home > away ? fixture.home : fixture.away);
  const single = fixture.top_scores?.[0];
  if (!single || (single.home === home && single.away === away)) {
    return `The likeliest result is ${result}, and ${home}–${away} is the likeliest score of all.`;
  }
  const compared = percent(single.prob) === percent(prob) ? "about as likely" : "likelier";
  return `The likeliest result is ${result}, and ${home}–${away} is the likeliest score that gives it. As a single score, ${single.home}–${single.away} is ${compared}.`;
}

/** The likeliest scores as tiles, our pick among them even if it is not one of the top few. */
function renderTopScores(fixture) {
  const pick = fixture.likely_score;
  const isPick = ({ home, away }) => home === pick.home && away === pick.away;
  const scores = fixture.top_scores ?? [];
  const shown = scores.some(isPick) ? scores : [pick, ...scores];
  return el("ul", "top-scores", ...shown.map((score) => el("li", isPick(score) ? "top-score top-score--pick" : "top-score",
    el("span", "num", `${score.home}–${score.away}`), el("span", null, `${percent(score.prob)} chance`))));
}

function renderScore(fixture) {
  const { home, away } = fixture.likely_score;
  const team = (name) => el("div", "score-team", crest(name), el("span", null, name));
  const digits = el("p", "score-digits", spoken(`${fixture.home} ${home}, ${fixture.away} ${away}`),
    ...[el("span", "num", home), el("span", "score-dash"), el("span", "num", away)].map((node) => {
      node.setAttribute("aria-hidden", "true");
      return node;
    }));
  const section = el("div", "part-half", el("h2", null, "The likely score"),
    el("div", "score", team(fixture.home), digits, team(fixture.away)),
    el("p", null, scoreNote(fixture)),
    renderTopScores(fixture),
    el("p", "quiet", "An exact score is a long shot: even the likeliest one usually has about a one in ten chance. Read it as the shape of the match, not a promise."));
  return sheet(el("section", "part score-part", section, renderScoreMap(fixture)));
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

function renderModel(fixture) {
  const { form_effect: effect, expected_goals: goals } = fixture;
  const block = (title, ...text) => el("div", "side", el("h3", null, title), ...text.map((line) => (typeof line === "string" ? el("p", null, line) : line)));
  const meetings = fixture.head_to_head ?? [];
  return part("Behind the score", el("div", "sides",
    block("What the model expects",
      `Our model expects about ${number(goals.home)} goals for ${fixture.home} and ${number(goals.away)} for ${fixture.away}. It rates every team's attack and defence from years of ${fixture.uses_shots ? "results, and from this season's shots on target" : "results"}, counting recent ones most.`,
      "Lineups shape the advice on this page but not the score: we have too few of them to prove they would improve it."),
    effect ? block("What form changed",
      `${fixture.uses_shots ? "Recent shots on target are already part of this. " : ""}Without the adjustment for goals in the last ten matches it would have been ${number(effect.without.home, 2)} and ${number(effect.without.away, 2)}, instead of ${number(goals.home, 2)} and ${number(goals.away, 2)}. Form moves the forecast only a little, because in past seasons bigger adjustments made it worse.`,
      more("The goals behind it", el("p", null, formSentence(fixture.home, effect.home, fixture.date)), el("p", null, formSentence(fixture.away, effect.away, fixture.date)))) : null,
    meetings.length ? block("Last meetings", el("ul", "meetings", ...meetings.map((m) => el("li", null,
      el("span", null, `${m.home} ${m.home_goals}–${m.away_goals} ${m.away}`), el("span", "quiet", formatShortDate(m.date)))))) : null));
}

const renderLikelyScore = (fixture, plan) => panel("likely-score", "Likely score",
  renderScore(fixture),
  plan?.duels.length ? part("Side by side", renderSideBySide(plan.duels, [fixture.home, fixture.away]),
    el("p", "quiet", "The small number is the rank in their league, 1st being the best.")) : null,
  renderModel(fixture));

// ---------------------------------------------------------------- Last ten

function renderPast(names, fixture, plan) {
  const lists = SIDES.map((side, i) => (plan ? plan.teams[i].last_matches : fixture.form[side]));
  return panel("last-ten", "Last ten",
    part("What decided the last ten", bothTeams(names, (i) => (lists[i].length
      ? [el("p", "quiet", `${plan?.teams[i].last_matches_label ?? `Last ${lists[i].length} matches`}, latest first. Choose one to see what decided it.`),
        ...renderLastTen(names[i], lists[i])]
      : el("p", "quiet", "No recent matches in our data.")))),
    plan ? part("What keeps going wrong", bothTeams(names, (i) => {
      const { problems, beaten_by: beaten } = plan.teams[i];
      return [...problems.map((problem) => point(problem.title, problem.text, problem.evidence)),
        problems.length ? null : el("p", "quiet", "No problem has come back often enough to call it a pattern."),
        beaten ? point("How opponents have stopped them", beaten.text, beaten.evidence) : null];
    })) : null);
}

// ---------------------------------------------------------------- Team news

const STATUS = { out: "Out", doubt: "Doubt", back: "Back" };

/** "Calf injury, out on 19 Dec". A list from days ago says what was true then, not what is true now. */
function newsLine(item, team, matchDate) {
  if (item.reason === "Rest" && item.as_of) {
    return `Rested on ${shortDay(item.as_of)}${item.status === "back" ? ", back in our eleven" : ""}`;
  }
  const reason = (item.reason ?? "Unknown reason").toLowerCase().replace(" - acl", " (ACL)").replace("jumpers", "jumper's");
  const since = item.as_of === matchDate ? "out of this match"
    : !item.as_of ? "listed as out"
      : item.as_of > (team.news_as_of ?? "") ? `out of the match on ${shortDay(item.as_of)}` : `out on ${shortDay(item.as_of)}`;
  const picked = team.players.some((player) => player.name === item.name) ? ", in our eleven" : "";
  return `${reason[0].toUpperCase()}${reason.slice(1)}, ${since}${item.status === "out" ? "" : picked}`;
}

/** Injuries, bans and returns, with the match the list was made for. */
function renderNews(team, matchDate) {
  const asOf = team.news_as_of;
  if (!team.news?.length) {
    return el("p", null, asOf
      ? `Nobody was listed as injured or suspended for the match on ${shortDay(asOf)}. News since then is not in our list.`
      : "No injury list for this team yet, so someone in our eleven may be unavailable.");
  }
  const short = shortNames(team.news);
  return el("div", "news-block",
    el("ul", "news", ...team.news.map((item) => el("li", null,
      el("div", null, el("strong", null, short.get(item)), el("span", "quiet", newsLine(item, team, matchDate))),
      el("span", `pill pill--${item.status}`, STATUS[item.status] ?? item.status)))),
    asOf === matchDate ? null : el("p", "quiet", `${asOf ? `From the list for the match on ${shortDay(asOf)}. ` : ""}Players may have recovered since, and newer absences are not in it.`),
    more("What we know about each", ...team.news.map((item) => el("p", null, item.text))));
}

function renderTeam(team, matchDate) {
  if (!team) {
    return el("p", "quiet", "No recent lineups downloaded for this team yet, so none is guessed.");
  }
  const { of } = team.players[0];
  const inNews = new Set((team.news ?? []).map((item) => item.name));
  const missing = team.absent.filter((player) => !inNews.has(player.name));
  const sure = team.players.filter((player) => player.starts === player.of).length;
  return [
    renderNews(team, matchDate),
    el("div", "point", el("h4", null, "Our eleven"), el("p", "num shape", team.formation),
      el("p", null, `${sure} of the eleven started ${of === 1 ? "the only match" : `all of the last ${of} matches`} we have, the latest on ${shortDay(team.matches[0].date)}.` +
        (team.confidence === "low" ? " That is too little to be sure of much." : ""))),
    ...team.advice.map((tip) => point(tip.title, tip.text, tip.evidence)),
    team.contests.length ? el("div", "point", el("h4", null, "Close calls"), ...team.contests.map((call) => {
      const out = (team.news ?? []).some((item) => item.name === call.other && item.status === "out");
      return el("p", null, `${call.pick} (${plural(call.pick_starts, "start")}) ahead of ${call.other} (${call.other_starts}${out ? ", listed as out" : ""})`);
    })) : null,
    missing.length ? el("div", "point", el("h4", null, "Probably missing"), ...missing.map((player) =>
      el("p", null, `${player.name}: ${player.reason.replace(/\d{4}-\d{2}-\d{2}/g, formatShortDate)}`))) : null,
  ];
}

const renderTeamNews = (names, teams, matchDate) => panel("team-news", "Team news",
  part("Who is in, who is out", bothTeams(names, (i) => renderTeam(teams[i], matchDate))));

// ---------------------------------------------------------------- Putting it together

/**
 * "Matches" goes back to the list the visitor came from, which the browser
 * still has as it was left. Without one behind us it is a normal link.
 */
function setUpBack(league) {
  const back = document.getElementById("back");
  back.href = `matches.html#${league.code}`;
  back.setAttribute("aria-label", `Matches, ${league.name}`);
  if (!history.state) { // just arrived: only now is it certain that the step behind us is where we came from
    const folder = new URL(".", location.href).href;
    const cameFrom = document.referrer.split(/[?#]/)[0];
    history.replaceState({ opened: 0, list: history.length > 1 && cameFrom === `${folder}matches.html` }, "");
  }
  back.addEventListener("click", (event) => {
    if (history.state?.list && !event.metaKey && !event.ctrlKey && !event.shiftKey) {
      event.preventDefault();
      history.go(-1 - openedTabs());
    }
  });
}

function renderMatchPage({ league, fixture, plan, lineup, team_pages: pages = [] }) {
  const names = [fixture.home, fixture.away];
  const title = names.join(" v ");
  if (!document.documentElement.dataset.match) { // a match's own page already has its title (see footy/pack.py)
    document.title = `${title} · Arbiter`;
  }
  setUpBack(league);
  const teams = SIDES.map((side) => lineup?.teams.find((team) => team?.side === side && team.players?.length === 11) ?? null);
  const panels = [
    renderPlan(names, teams, plan),
    renderPast(names, fixture, plan),
    renderLikelyScore(fixture, plan),
    renderTeamNews(names, teams, fixture.date),
  ];
  const page = dressIn(el("div", "page"), ...names);
  app.replaceChildren(renderTop(league, fixture, plan, pages), page);
  openScene({ home: fixture.home, away: fixture.away, flags: flagsOf(fixture.home, fixture.away), percents: percentsOf(fixture) });
  // Where the first screen has no room for the fact behind the question, it opens the page below.
  arrange(page, panels, ["plan", "likely-score", "last-ten", "team-news"], plan?.headline ? el("p", "headline-below", plan.headline) : null);
  setUpTouch();
}

async function start() {
  try {
    const id = document.documentElement.dataset.match ?? new URLSearchParams(location.search).get("m") ?? "";
    // Only a plain file name: an address must not be able to point elsewhere.
    const match = /^[\p{L}\p{M}\d_-]+$/u.test(id) ? await loadData(`matches/${encodeURIComponent(id)}`) : null;
    if (match) {
      renderMatchPage(match);
      return;
    }
    app.replaceChildren(el("div", "status", el("h1", null, "This match is not on the list"),
      el("p", null, "It has probably been played already, or the link is wrong. Upcoming matches are on the list of matches.")));
  } catch (error) {
    console.error(error);
    app.replaceChildren(renderProblem("The match could not be loaded. Check your connection and try again."));
  }
}

startScene();
start();
