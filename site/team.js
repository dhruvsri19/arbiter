// One team's season: the matches to come, then the ones already played, in every competition we have.
import { crest, el, loadData, matchAddress, renderProblem, spoken } from "./dom.js";
import { formatShortDate, momentInIndia, ordinal } from "./format.js";

const app = document.getElementById("app");
const COMING_SHOWN = 6; // the rest of the season is one tap away
const PLAYED_SHOWN = 10;
const RESULTS = { W: "Won", D: "Drew", L: "Lost" };
const VENUES = { H: "Home", A: "Away", N: "Neutral ground" };
const OPEN = { "no result": "Result to come", "under way": "Under way", moved: "Postponed", off: "Cancelled" };

const shortDay = (date) => formatShortDate(date).replace(/ \d+$/, "");
const resultOf = ([ours, theirs]) => (ours > theirs ? "W" : ours < theirs ? "L" : "D");

/** Day and time in India. Before the time is fixed, the league's day is only the middle of the round. */
const whenOf = (match) => (match.kickoff ? momentInIndia(match.kickoff) : { date: match.date, time: null });

/** How a cup match was settled after 90 minutes, or null. The score is the one after extra time. */
function endingOf({ penalties, extra_time: extraTime }) {
  if (penalties) {
    return `${penalties[0] > penalties[1] ? "Won" : "Lost"} ${penalties.join("–")} on penalties`;
  }
  return extraTime ? "After extra time" : null;
}

/** What stands at the end of a row: the result, the kickoff, or why there is none. */
function renderEnd(match) {
  if (match.score) {
    const letter = resultOf(match.score);
    return el("span", `result result--${letter}`, spoken(`${RESULTS[letter]} `), el("span", "num", match.score.join("–")));
  }
  const { time } = whenOf(match);
  return el("span", "season-time", OPEN[match.status] ?? time ?? "Date not fixed", time && !OPEN[match.status] ? el("span", "quiet", "IST") : null);
}

/** One match. It is a link if there is a page to open: our analysis of a past match, or the forecast of a coming one. */
function renderMatch(match, team) {
  const address = match.past ? `past.html?m=${encodeURIComponent(match.past.id)}&team=${encodeURIComponent(team.id)}`
    : match.forecast ? matchAddress(match.forecast.id) : null;
  const row = el(address ? "a" : "div", address ? "season-match season-match--open" : "season-match",
    el("span", "season-when", el("span", null, match.status === "moved" ? "New date to come" : shortDay(whenOf(match).date)), el("span", "quiet", match.competition)),
    crest(match.opponent, match.crest),
    el("span", "season-opponent", el("strong", null, match.opponent),
      el("span", "quiet", [VENUES[match.venue], endingOf(match), match.verdict, match.forecast ? "Forecast and game plan" : null].filter(Boolean).join(" · "))),
    renderEnd(match));
  if (address) {
    row.href = address;
  }
  return el("li", null, row);
}

function renderList(title, note, matches, shown, team, none) {
  const list = (some) => el("ul", "season", ...some.map((match) => renderMatch(match, team)));
  const rest = matches.slice(shown);
  return el("section", "part", el("h2", null, title),
    el("p", "quiet", matches.length ? note : none),
    matches.length ? list(matches.slice(0, shown)) : null,
    rest.length ? el("details", "later", el("summary", "button button--quiet", `Show ${rest.length} more`), list(rest)) : null);
}

const placeOf = ({ league, position, points, played }) =>
  `${ordinal(position)} in ${league === "La Liga" ? league : `the ${league}`}, ${points} ${points === 1 ? "point" : "points"} from ${played}`;

function renderTeam(team) {
  document.title = `${team.name} · Arbiter`;
  const played = team.matches.filter(({ score }) => score).reverse();
  // Matches without a new date go last: nobody knows when they will be played.
  const undated = ({ status }) => status === "moved" || status === "off";
  const open = team.matches.filter(({ score }) => !score);
  const coming = [...open.filter((match) => !undated(match)), ...open.filter(undated)];
  const head = el("div", "team-head", crest(team.name), el("div", null, el("h1", null, team.name),
    ...team.places.map((place) => el("p", null, placeOf(place))),
    team.missing.length ? el("p", "quiet", `Not in these lists today: ${team.missing.join(", ")}.`) : null));
  return el("div", "page team-page", head, el("div", "sides",
    renderList("Coming up", "Open a match with a forecast for its game plan and line-ups. The other league and Champions League matches get theirs when they are among the next ones. Cup matches are only listed. Dates can still change.",
      coming, COMING_SHOWN, team, "No matches to come in our data."),
    renderList("Played", played.some(({ past }) => past) ? "Open a league or Champions League match to see how both teams played." : "Only the scores are available today.",
      played, PLAYED_SHOWN, team, team.missing.length ? "No played matches in our data today." : "No matches played yet this season.")),
    el("p", "quiet", team.ours ? "Friendlies and the UEFA Super Cup are not covered." : "Only this team's Champions League matches are covered."));
}

async function start() {
  try {
    const query = new URLSearchParams(location.search);
    const [id, from] = [query.get("t") ?? "", query.get("from")];
    // Only a plain file name: an address must not be able to point elsewhere.
    const team = /^[\p{L}\p{M}\d._-]+$/u.test(id) ? await loadData(`teams/${encodeURIComponent(id)}`) : null;
    if (!team) {
      app.replaceChildren(el("div", "status", el("h1", null, "We have no page for this team"),
        el("p", null, "The link may be wrong. The league tables lead to every team we follow.")));
      return;
    }
    const code = team.places.find((place) => place.code === from)?.code ?? team.places[0]?.code;
    document.getElementById("back").href = code ? `table.html#${code}` : "table.html";
    document.getElementById("back").setAttribute("aria-label", "League table");
    app.replaceChildren(renderTeam(team));
  } catch (error) {
    console.error(error);
    app.replaceChildren(renderProblem("The team could not be loaded. Check your connection and try again."));
  }
}

start();
