// A match that is over: how each team played, and the numbers behind it.
import { renderMatchNumbers } from "./charts.js";
import { crest, dressIn, el, loadData, renderProblem, renderResult, teamAddress } from "./dom.js";
import { formatDate, momentInIndia } from "./format.js";

const app = document.getElementById("app");

/** "At half-time it was 1–0." with what came after the break, or nothing if we don't know. */
function renderHalves({ half, score, home, away }) {
  if (!half) {
    return null;
  }
  const later = score.map((goals, i) => goals - half[i]);
  const after = later[0] === later[1] ? (later[0] ? `${later.join("–")} after the break` : "no goals after the break")
    : `${later[0] > later[1] ? home : away} won the second half ${Math.max(...later)}–${Math.min(...later)}`;
  return el("p", "headline", `${half.join("–")} at half-time, then ${after}.`);
}

/** One side's story: the verdict, why, and what was unlike its other matches. */
function renderSide(side) {
  return el("div", "side", el("h3", "club", crest(side.team), side.team),
    el("div", "point", el("h4", null, side.verdict), el("p", null, side.why)),
    ...side.unusual.map(({ title, text }) => el("div", "point", el("h4", null, title), el("p", null, text))));
}

function renderMatch(match) {
  document.title = `${match.home} ${match.score.join("–")} ${match.away} · Arbiter`;
  document.getElementById("league").textContent = match.competition;
  const names = [match.home, match.away];
  const known = Object.keys(match.numbers).length > 0;
  const page = dressIn(el("div", "page",
    el("section", "part", el("h2", null, "How each team played"), el("div", "sides", ...match.sides.map(renderSide))),
    el("section", "part", el("h2", null, "The numbers"), known ? renderMatchNumbers(match.numbers)
      : el("p", "quiet", match.league === "CL" ? "Our sources give only the goals for Champions League matches, so there are no shots or chances to compare."
        : "The shots and chances of this match are not in our data yet. They usually follow within a few days."),
    known ? el("p", "quiet", `The numbers of ${match.home} are on the left. The verdicts compare the chances with the score; what a team set out to do is not in the data.`) : null)), ...names);
  app.replaceChildren(el("h1", "visually-hidden", names.join(" v ")),
    renderResult(match, `${match.competition}, ${formatDate(match.kickoff ? momentInIndia(match.kickoff).date : match.date)}`, renderHalves(match)), page);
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
    const cameFrom = match.team_pages.find((page) => page && page.id === query.get("team")) ?? match.team_pages.find(Boolean);
    const back = document.getElementById("back");
    back.href = teamAddress(cameFrom) ?? "table.html";
    back.setAttribute("aria-label", "The team's matches");
    renderMatch(match);
  } catch (error) {
    console.error(error);
    app.replaceChildren(renderProblem("The match could not be loaded. Check your connection and try again."));
  }
}

start();
