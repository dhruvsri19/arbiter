// A match that is over: how each team played, and the numbers behind it.
import { renderMatchNumbers } from "./charts.js";
import { crest, dressIn, el, glassy, loadData, renderProblem, sheet, teamAddress } from "./dom.js";
import { formatDate, momentInIndia } from "./format.js";
import { flagsOf } from "./opening.js";
import { openScene, piece, renderStage, setUpTouch, startScene } from "./scene.js";

const app = document.getElementById("app");

/** "At half-time it was 1–0." with what came after the break, or nothing if we don't know. */
function renderHalves({ half, score, home, away }) {
  if (!half) {
    return null;
  }
  const later = score.map((goals, i) => goals - half[i]);
  const after = later[0] === later[1] ? (later[0] ? `${later.join("–")} after the break` : "no goals after the break")
    : `${later[0] > later[1] ? home : away} won the second half ${Math.max(...later)}–${Math.min(...later)}`;
  return `${half.join("–")} at half-time, then ${after}.`;
}

/** One side's story: the verdict, why, and what was unlike its other matches. */
function renderSide(side) {
  return el("div", "side", el("h3", "club", crest(side.team), side.team),
    el("div", "point", el("h4", null, side.verdict), el("p", null, side.why)),
    ...side.unusual.map(({ title, text }) => el("div", "point", el("h4", null, title), el("p", null, text))));
}

/** The first screen: the score takes the place of the chances, and neither side gets more room. */
function renderTop(match, from) {
  const goals = (i, side) => piece(side, { name: match[side], value: String(match.score[i]), word: match.score[i] === 1 ? "goal" : "goals", about: ` for ${match[side]}`, share: 50 });
  const line = (id, text) => { const node = el("p", null, text); node.id = id; return node; };
  const back = el("a", "press share", from ? `${from.name}: the season` : "League tables");
  back.id = "back";
  back.href = teamAddress(from) ?? "table.html";
  return renderStage(match.home, match.away, [goals(0, "home"), goals(1, "away")],
    [line("question", renderHalves(match) ?? `It finished ${match.score.join("–")}.`),
      line("when", `${match.competition}, ${formatDate(match.kickoff ? momentInIndia(match.kickoff).date : match.date)}`)],
    [glassy(back, { frost: 0.5 })]);
}

function renderMatch(match, from) {
  document.title = `${match.home} ${match.score.join("–")} ${match.away} · Arbiter`;
  const names = [match.home, match.away];
  const known = Object.keys(match.numbers).length > 0;
  const part = (title, ...content) => sheet(el("section", "part", el("h2", null, title), ...content));
  const page = dressIn(el("div", "page",
    part("How each team played", el("div", "sides", ...match.sides.map(renderSide))),
    part("The numbers", known ? renderMatchNumbers(match.numbers, names)
      : el("p", "quiet", match.league === "CL" ? "Our sources give only the goals for Champions League matches, so there are no shots or chances to compare."
        : "The shots and chances of this match are not in our data yet. They usually follow within a few days."),
    known ? el("p", "quiet", `The numbers of ${match.home} are on the left. The verdicts compare the chances with the score; what a team set out to do is not in the data.`) : null)), ...names);
  app.replaceChildren(renderTop(match, from), page);
  openScene({ home: match.home, away: match.away, flags: flagsOf(match.home, match.away) });
  setUpTouch();
}

async function start() {
  try {
    const query = new URLSearchParams(location.search);
    const id = query.get("m") ?? "";
    // Only a plain file name: an address must not be able to point elsewhere.
    const match = /^[\p{L}\p{M}\d._-]+$/u.test(id) ? await loadData(`past/${encodeURIComponent(id)}`) : null;
    if (!match) {
      app.replaceChildren(el("div", "status", el("h1", null, "We have no analysis of this match"),
        el("p", null, "The link may be wrong, or the match is from another season.")));
      return;
    }
    const pages = match.team_pages.map((page, i) => page && { ...page, name: [match.home, match.away][i] });
    renderMatch(match, pages.find((page) => page && page.id === query.get("team")) ?? pages.find(Boolean));
  } catch (error) {
    console.error(error);
    app.replaceChildren(renderProblem("The match could not be loaded. Check your connection and try again."));
  }
}

startScene();
start();
