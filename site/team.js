// One team's season: the matches to come, then the ones already played, in every competition we have.
import { crest, el, loadData, matchAddress, renderProblem, sheet, spoken } from "./dom.js";
import { formatDate, formatShortDate, momentInIndia, ordinal } from "./format.js";
import { flagsOf } from "./opening.js";
import { openScene, piece, renderStage, setUpTouch, startScene } from "./scene.js";
import { TEAM_FIELDS } from "./teams.js";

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
  const row = el(address ? "a" : "div", "season-match",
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
  return sheet(el("section", "part", el("h2", null, title),
    el("p", "quiet", matches.length ? note : none),
    matches.length ? list(matches.slice(0, shown)) : null,
    rest.length ? el("details", "later", el("summary", null, `Show ${rest.length} more`), list(rest)) : null));
}

/** The first screen: the club's own colours and name, where it stands in each table, and its next match. */
function renderTop(team, played, coming) {
  const pieces = team.places.map(({ code, league, position, points, played }, i) => piece("place", { name: i ? null : team.name, value: ordinal(position),
    word: `in ${league === "La Liga" ? league : `the ${league}`}, ${points} ${points === 1 ? "point" : "points"} from ${played}`,
    href: `table.html#${code}`, about: ", the table", share: 100 / team.places.length }));
  const next = coming.find((match) => match.kickoff && !OPEN[match.status] && Date.parse(match.kickoff) > Date.now());
  const line = (id, text) => { const node = el("p", null, text); node.id = id; return node; };
  const { date, time } = next ? whenOf(next) : {};
  const go = next?.forecast ? el("a", "main press", "Open the match", spoken(`: ${team.name} and ${next.opponent}`)) : null;
  if (go) go.href = matchAddress(next.forecast.id);
  return renderStage(team.name, null, pieces.length ? pieces : [piece("place", { name: team.name, value: String(played.length), word: `${played.length === 1 ? "match" : "matches"} played in our data`, share: 100 })],
    [line("question", next ? `Next: ${next.opponent}, ${VENUES[next.venue].toLowerCase()}` : coming.length ? "No date for the next match yet" : "No matches to come in our data"),
      next ? line("when", `${next.competition}, ${formatDate(date).replace(/ \d{4}$/, "")}, ${time} IST`) : null].filter(Boolean),
    [go].filter(Boolean));
}

function renderTeam(team) {
  document.title = `${team.name} · Arbiter`;
  const played = team.matches.filter(({ score }) => score).reverse();
  // Matches without a new date go last: nobody knows when they will be played.
  const undated = ({ status }) => status === "moved" || status === "off";
  const open = team.matches.filter(({ score }) => !score);
  const coming = [...open.filter((match) => !undated(match)), ...open.filter(undated)];
  return [renderTop(team, played, coming), el("div", "page",
    ...(team.missing.length ? [el("p", "quiet page-note", `Not in these lists today: ${team.missing.join(", ")}.`)] : []),
    el("div", "pair",
    renderList("Coming up", "Open a match with a forecast for its game plan and line-ups. The other league and Champions League matches get theirs when they are among the next ones. Cup matches are only listed. Dates can still change.",
      coming, COMING_SHOWN, team, "No matches to come in our data."),
    renderList("Played", played.some(({ past }) => past) ? "Open a league or Champions League match to see how both teams played." : "Only the scores are available today.",
      played, PLAYED_SHOWN, team, team.missing.length ? "No played matches in our data today." : "No matches played yet this season.")),
    el("p", "quiet page-note", team.ours ? "Friendlies and the UEFA Super Cup are not covered." : "Only this team's Champions League matches are covered."))];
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
    app.replaceChildren(...renderTeam(team));
    const code = team.places.find((place) => place.code === from)?.code ?? team.places[0]?.code;
    if (code) {
      document.getElementById("tables").href = `table.html#${code}`;
    }
    const [first, second] = TEAM_FIELDS[team.name] ?? flagsOf(team.name, team.name);
    openScene({ home: team.name, flags: [first, second ?? first] });
    setUpTouch();
  } catch (error) {
    console.error(error);
    app.replaceChildren(renderProblem("The team could not be loaded. Check your connection and try again."));
  }
}

startScene();
start();
