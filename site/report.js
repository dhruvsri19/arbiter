import {
  el,
  renderCommandMessage,
  renderOutcomes,
  renderTableWrap,
  renderVersus,
  teamDisc,
} from "./dom.js";
import {
  compareLineupTest,
  formatDate,
  formatShortDate,
  groupInsights,
  groupPlayersByPosition,
} from "./format.js";

const COMPETITION_CODES = {
  "Premier League": "E0",
  "La Liga": "SP1",
  "Champions League": "CL",
};

const MONTHS_SHORT = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun",
  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
];

const appEl = document.getElementById("app");
const updatedAtEl = document.getElementById("updated-at");

const matchId = new URLSearchParams(window.location.search).get("match");
let cleanupScrollSpy = null;

function isNum(value) {
  return typeof value === "number" && Number.isFinite(value);
}

function safeFormatDate(isoDate) {
  if (typeof isoDate === "string" && /^\d{4}-\d{2}-\d{2}$/.test(isoDate)) {
    return formatDate(isoDate);
  }
  return typeof isoDate === "string" && isoDate ? isoDate : "";
}

function safeFormatShortDate(isoDate) {
  if (typeof isoDate === "string" && /^\d{4}-\d{2}-\d{2}$/.test(isoDate)) {
    return formatShortDate(isoDate);
  }
  return typeof isoDate === "string" && isoDate ? isoDate : "\u2014";
}

function formatUpdatedShort(isoTimestamp) {
  if (!isoTimestamp) {
    return "";
  }
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) {
    return `Updated ${isoTimestamp}`;
  }
  const day = parsed.getUTCDate();
  const month = MONTHS_SHORT[parsed.getUTCMonth()];
  const hh = String(parsed.getUTCHours()).padStart(2, "0");
  const mm = String(parsed.getUTCMinutes()).padStart(2, "0");
  return `Updated ${day} ${month}, ${hh}:${mm} UTC`;
}

function formatPercent(value) {
  return isNum(value) ? `${Math.round(value * 100)}%` : "\u2014";
}

function formatMeasure(value, unit) {
  if (!isNum(value)) {
    return "\u2014";
  }
  return unit === "percent" ? `${Math.round(value * 100)}%` : value.toFixed(1);
}

function resolveCompetitionCode(competitionName, id) {
  if (competitionName && Object.hasOwn(COMPETITION_CODES, competitionName)) {
    return COMPETITION_CODES[competitionName];
  }
  if (typeof id === "string") {
    const prefix = id.split("_")[0];
    if (Object.values(COMPETITION_CODES).includes(prefix)) {
      return prefix;
    }
  }
  return null;
}

function setActiveCompetition(code) {
  const tabs = document.querySelectorAll(".topbar nav.tabs a.tab[data-code]");
  for (const tab of tabs) {
    if (code && tab.dataset.code === code) {
      tab.setAttribute("aria-current", "true");
    } else {
      tab.removeAttribute("aria-current");
    }
  }
}

function buildBackLink(code) {
  const link = el("a", "back", "All predictions");
  link.href = code ? `index.html#${code}` : "index.html";
  return link;
}

function renderStatusState(node, compCode = null) {
  cleanupScrollSpy?.();
  cleanupScrollSpy = null;
  setActiveCompetition(compCode);
  appEl.replaceChildren(buildBackLink(compCode), node);
}

function renderUnknownMatch() {
  document.title = "Match preview — Matchday Model";
  const compCode = resolveCompetitionCode(null, matchId);
  renderStatusState(
    el(
      "p",
      "status",
      "There is no preview for this match. It may have been played already, or its lineup data has not been collected yet."
    ),
    compCode
  );
}

function renderMissingFile() {
  renderStatusState(
    renderCommandMessage(
      "The example report has not been built yet. Run ",
      "python3 -m footy.report",
      " to generate it."
    )
  );
}

function renderBrokenFile() {
  renderStatusState(
    renderCommandMessage(
      "The example report could not be loaded because the file is unreadable or invalid. Run ",
      "python3 -m footy.report",
      " to rebuild it."
    )
  );
}

function buildTable(headers, rows, ariaLabel, { textCols = [] } = {}) {
  const table = el("table", "table");
  const thead = el("thead");
  const headRow = el("tr");
  headers.forEach((label, index) => {
    const th = el("th", textCols.includes(index) ? "cell-text" : null, label);
    th.scope = "col";
    headRow.append(th);
  });
  thead.append(headRow);

  const tbody = el("tbody");
  for (const cells of rows) {
    const row = el("tr");
    cells.forEach((value, index) => {
      const td = el("td", textCols.includes(index) ? "cell-text" : null);
      td.append(value ?? "\u2014");
      row.append(td);
    });
    tbody.append(row);
  }
  table.append(thead, tbody);
  return renderTableWrap(table, ariaLabel);
}

function buildTeamCardHeader(team, extraText) {
  const head = el("div", "team");
  const name = team?.name || (team?.side === "away" ? "Away" : "Home");
  head.append(teamDisc(name), el("h3", "card-title", name));
  if (extraText) {
    head.append(el("span", "muted", extraText));
  }
  return head;
}

function renderHero(data) {
  const match = data.match ?? {};
  const home = match.home || "Home";
  const away = match.away || "Away";
  const upcoming = data.kind === "upcoming";
  const pred = data.prediction ?? {};

  const section = el("section", "card hero");
  section.append(el("h1", "visually-hidden", `${home} v ${away}`));

  const compPart = match.competition
    ? match.season
      ? `${match.competition} (${match.season})`
      : match.competition
    : null;
  const datePart = safeFormatDate(match.date) || null;
  const metaText = [compPart, datePart].filter(Boolean).join(" \u00b7 ");
  if (metaText) {
    section.append(el("p", "hero-meta", metaText));
  }

  const ls = pred.likely_score;
  const hasLikely = ls && isNum(ls.home) && isNum(ls.away);
  const actual = data.actual;
  const hasActual =
    !upcoming && actual && isNum(actual.home_goals) && isNum(actual.away_goals);

  if (hasActual) {
    section.append(
      renderVersus(
        home,
        away,
        { home: actual.home_goals, away: actual.away_goals },
        "Final score"
      )
    );
  } else if (hasLikely) {
    section.append(renderVersus(home, away, ls, "Likeliest score"));
  } else {
    section.append(
      renderVersus(
        home,
        away,
        { home: "\u2014", away: "\u2014" },
        upcoming ? "Likeliest score unavailable" : "Score unavailable"
      )
    );
  }

  const probs = pred.probs;
  if (probs && isNum(probs.home) && isNum(probs.draw) && isNum(probs.away)) {
    section.append(renderOutcomes(home, away, probs));
  }

  const facts = el("dl", "facts");
  const addFact = (label, value) => {
    const row = el("div", "fact");
    row.append(el("dt", null, label), el("dd", null, value));
    facts.append(row);
  };

  if (!upcoming && !hasActual) {
    addFact("Final score", "Not available");
  }
  if (!upcoming && hasLikely) {
    const chance = isNum(ls.prob) ? ` (${formatPercent(ls.prob)})` : "";
    addFact("Predicted likeliest score", `${ls.home}\u2013${ls.away}${chance}`);
  } else if (upcoming && hasLikely && isNum(ls.prob)) {
    addFact("Likeliest score chance", formatPercent(ls.prob));
  }

  const xg = pred.expected_goals;
  if (xg && isNum(xg.home) && isNum(xg.away)) {
    addFact("Expected goals", `${xg.home.toFixed(2)} \u2013 ${xg.away.toFixed(2)}`);
  }

  if (facts.hasChildNodes()) {
    section.append(facts);
  }

  if (upcoming) {
    section.append(
      el(
        "p",
        "warning",
        "This match has not been played yet. The lineups are our guesses from recent team sheets, and do not know about injuries."
      )
    );
  } else {
    const throughText = safeFormatDate(data.data_through) || "match day";
    section.append(
      el(
        "p",
        "warning",
        `This is a past match. The report uses only matches played up to ${throughText}, and shows what the site could provide for upcoming games if current lineup and match-event data were available.`
      )
    );
  }

  return section;
}

function renderSubnav(sections) {
  const nav = el("nav", "subnav tabs");
  nav.setAttribute("aria-label", "Sections");
  sections.forEach((sec, index) => {
    const link = el("a", "tab", sec.label);
    link.href = `#${sec.id}`;
    link.setAttribute("aria-current", index === 0 ? "true" : "false");
    nav.append(link);
  });
  return nav;
}

function setupScrollSpy(nav, sections) {
  if (sections.length === 0) {
    return () => {};
  }
  const links = new Map(
    sections.map((sec, index) => [sec.id, nav.children[index]])
  );
  const visible = new Set();

  const markCurrent = (activeId) => {
    for (const [id, link] of links) {
      link?.setAttribute("aria-current", id === activeId ? "true" : "false");
    }
  };

  const isAtBottom = () =>
    window.innerHeight + window.scrollY >=
    document.documentElement.scrollHeight - 4;

  const updateFromViewport = () => {
    if (isAtBottom()) {
      markCurrent(sections[sections.length - 1].id);
      return;
    }
    const firstVisible = sections.find((sec) => visible.has(sec.id));
    if (firstVisible) {
      markCurrent(firstVisible.id);
      return;
    }
    let fallbackId = sections[0].id;
    for (const sec of sections) {
      if (sec.element.getBoundingClientRect().top <= 160) {
        fallbackId = sec.id;
      }
    }
    markCurrent(fallbackId);
  };

  for (const sec of sections) {
    links.get(sec.id)?.addEventListener("click", () => markCurrent(sec.id));
  }

  let observer = null;
  if (typeof IntersectionObserver !== "undefined") {
    observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            visible.add(entry.target.id);
          } else {
            visible.delete(entry.target.id);
          }
        }
        updateFromViewport();
      },
      { rootMargin: "-130px 0px -55% 0px" }
    );
    for (const sec of sections) {
      observer.observe(sec.element);
    }
  }

  window.addEventListener("scroll", updateFromViewport, { passive: true });
  return () => {
    observer?.disconnect();
    window.removeEventListener("scroll", updateFromViewport);
  };
}

function renderTacticsSection(teams) {
  const section = el("section", "section");
  section.id = "tactics";
  section.setAttribute("aria-labelledby", "tactics-heading");

  const heading = el("h2", "section-title", "Tactics");
  heading.id = "tactics-heading";
  section.append(
    heading,
    el(
      "p",
      "section-note",
      "What each team does well, where it struggles, and how it could play this match."
    )
  );

  const pair = el("div", "pair");
  for (const team of teams) {
    const card = el("section", "card card-pad");
    const sideLabel = team.side === "home" ? "Home" : team.side === "away" ? "Away" : "";
    card.append(buildTeamCardHeader(team, sideLabel));

    const grouped = groupInsights(team.insights);
    if (grouped.length === 0) {
      card.append(el("p", "note", "No insights recorded."));
    } else {
      for (const group of grouped) {
        card.append(el("h4", "insight-group", group.title));
        const list = el("ul");
        for (const insight of group.items) {
          const li = el("li", "insight");
          if (insight?.condition) {
            li.append(el("p", "insight-when", insight.condition));
          }
          li.append(el("p", "insight-text", insight?.text ?? ""));
          const evidence = insight?.evidence ? String(insight.evidence) : "";
          const sample = isNum(insight?.sample)
            ? `${insight.sample} ${insight.sample === 1 ? "match" : "matches"}`
            : "";
          const meta =
            evidence && sample
              ? `${evidence} (${sample})`
              : evidence || (sample ? `Based on ${sample}` : "");
          if (meta) {
            li.append(el("p", "insight-evidence", meta));
          }
          list.append(li);
        }
        card.append(list);
      }
    }
    pair.append(card);
  }
  section.append(pair);
  return section;
}

function sliceByCounts(list, counts) {
  const lines = [];
  let offset = 0;
  for (const count of counts) {
    lines.push(list.slice(offset, offset + count));
    offset += count;
  }
  return lines;
}

function splitFormationLines(formation, players) {
  const groups = groupPlayersByPosition(players);
  if (groups.length === 0) {
    return [];
  }
  const ordered = groups.flatMap((g) => g.players);
  const parts =
    typeof formation === "string" && formation.trim()
      ? formation.trim().split("-").map((n) => Number(n))
      : [];
  const validParts =
    parts.length > 0 && parts.every((n) => Number.isInteger(n) && n > 0);
  if (!validParts) {
    return groups.map((g) => g.players);
  }

  const totalParts = parts.reduce((sum, n) => sum + n, 0);
  const gkGroup = groups[0]?.code === "G" ? groups[0].players : [];
  const outfield = gkGroup.length > 0 ? ordered.slice(gkGroup.length) : ordered;

  if (gkGroup.length === 1 && totalParts === outfield.length) {
    return [gkGroup, ...sliceByCounts(outfield, parts)];
  }
  if (
    (gkGroup.length === 0 || parts[0] === gkGroup.length) &&
    totalParts === ordered.length
  ) {
    return sliceByCounts(ordered, parts);
  }
  return groups.map((g) => g.players);
}

function renderLineupsSection(teams) {
  const section = el("section", "section");
  section.id = "lineups";
  section.setAttribute("aria-labelledby", "lineups-heading");

  const heading = el("h2", "section-title", "Predicted lineups");
  heading.id = "lineups-heading";
  section.append(
    heading,
    el(
      "p",
      "section-note",
      "Our guess from recent team sheets. The number is how many recent matches a player started. It does not know about injuries."
    )
  );

  const pair = el("div", "pair");
  for (const team of teams) {
    const card = el("section", "card card-pad");
    const pl = team.predicted_lineup;
    const formationLabel = pl?.formation || "Unknown formation";
    card.append(buildTeamCardHeader(team, formationLabel));

    if (!pl) {
      card.append(el("p", "note", "No predicted lineup available."));
      pair.append(card);
      continue;
    }

    const actualPlayers = Array.isArray(pl.actual?.players)
      ? pl.actual.players
      : null;
    const actualSet = actualPlayers ? new Set(actualPlayers) : null;
    const lines = splitFormationLines(pl.formation, pl.players);

    if (lines.length === 0) {
      card.append(el("p", "note", "No predicted players listed."));
    } else {
      const pitch = el("div", "pitch");
      for (const line of lines) {
        const row = el("div", "pitch-line");
        for (const player of line) {
          const name = player?.name || "Unknown";
          const starts = isNum(player?.starts) ? player.starts : null;
          const started = actualSet ? actualSet.has(name) : null;

          const playerEl = el(
            "div",
            started === false ? "player player--missed" : "player"
          );
          const dot = el(
            "span",
            "player-dot",
            starts !== null ? String(starts) : "\u2014"
          );
          dot.setAttribute("aria-hidden", "true");
          playerEl.append(dot, el("span", null, name));

          const srParts = [];
          if (starts !== null) {
            srParts.push(`${starts} ${starts === 1 ? "start" : "starts"}`);
          }
          if (started === true) {
            srParts.push("started");
          } else if (started === false) {
            srParts.push("did not start");
          }
          if (srParts.length > 0) {
            playerEl.append(
              el("span", "visually-hidden", ` (${srParts.join(", ")})`)
            );
          }
          row.append(playerEl);
        }
        pitch.append(row);
      }
      card.append(pitch);
    }

    if (actualSet) {
      card.append(el("p", "note", "Outlined circles did not start."));
    }

    const facts = el("dl", "facts");
    const addFact = (label, value) => {
      const item = el("div", "fact");
      item.append(el("dt", null, label), el("dd", null, value));
      facts.append(item);
    };

    if (pl.actual) {
      addFact("Actual formation", pl.actual.formation || "\u2014");
      if (actualPlayers && actualPlayers.length > 0) {
        addFact("Actual starters", actualPlayers.join(", "));
      }
    }
    if (isNum(pl.correct)) {
      addFact("Predicted lineup", `${pl.correct} / 11 correct`);
    }
    if (isNum(pl.same_as_last_correct)) {
      addFact(
        "Same lineup as last match",
        `${pl.same_as_last_correct} / 11 correct`
      );
    }

    if (facts.hasChildNodes()) {
      card.append(facts);
    }

    pair.append(card);
  }
  section.append(pair);
  return section;
}

function formatTeamRecord(team) {
  const r = team?.record;
  if (!r) {
    return "\u2014";
  }
  return `${r.won ?? 0}-${r.drawn ?? 0}-${r.lost ?? 0}`;
}

function formatTeamGoals(team) {
  const r = team?.record;
  if (!r) {
    return "\u2014";
  }
  return `${r.goals_for ?? 0}\u2013${r.goals_against ?? 0}`;
}

function formatMatchCountNote(label, homeName, homeCount, awayName, awayCount) {
  if (isNum(homeCount) && isNum(awayCount)) {
    if (homeCount === awayCount) {
      return `${label}: ${homeCount} ${homeCount === 1 ? "match" : "matches"} each.`;
    }
    return `${label}: ${homeCount} matches for ${homeName}, ${awayCount} for ${awayName}.`;
  }
  if (isNum(homeCount)) {
    return `${label}: ${homeCount} ${homeCount === 1 ? "match" : "matches"} for ${homeName}.`;
  }
  if (isNum(awayCount)) {
    return `${label}: ${awayCount} ${awayCount === 1 ? "match" : "matches"} for ${awayName}.`;
  }
  return null;
}

function renderCompareSection(teams, dataThrough) {
  const home =
    teams.find((t) => t?.side === "home") ??
    (teams.every((t) => t?.side !== "away") ? teams[0] ?? null : null);
  const away =
    teams.find((t) => t?.side === "away" && t !== home) ??
    teams.find((t) => t !== home) ??
    null;

  const homeName = home?.name || "Home";
  const awayName = away?.name || "Away";

  const section = el("section", "section");
  section.id = "compare";
  section.setAttribute("aria-labelledby", "compare-heading");

  const heading = el("h2", "section-title", "Compare");
  heading.id = "compare-heading";
  section.append(
    heading,
    el(
      "p",
      "section-note",
      "Recent record, goals, expected goals, and lineup rotation side by side."
    )
  );

  const card = el("div", "card card-pad");
  card.append(
    el("h3", "card-title", `${homeName} (left) v ${awayName} (right)`),
    el("h4", "insight-group", "Per-match averages and record")
  );

  const compare = el("div", "compare");
  const addRow = (leftVal, label, rightVal) => {
    const row = el("div", "compare-row");
    row.append(
      el("b", null, leftVal),
      el("span", null, label),
      el("b", null, rightVal)
    );
    compare.append(row);
  };

  addRow(formatTeamRecord(home), "Record (W-D-L)", formatTeamRecord(away));
  addRow(formatTeamGoals(home), "Goals (for\u2013against)", formatTeamGoals(away));

  const perMatchGoal = (team, field) => {
    if (isNum(team?.chances?.[field])) {
      return team.chances[field].toFixed(1);
    }
    if (isNum(team?.record?.[field]) && isNum(team?.matches_used) && team.matches_used > 0) {
      return (team.record[field] / team.matches_used).toFixed(1);
    }
    return "\u2014";
  };

  addRow(
    perMatchGoal(home, "goals_for"),
    "Goals per match",
    perMatchGoal(away, "goals_for")
  );
  addRow(
    perMatchGoal(home, "goals_against"),
    "Goals conceded per match",
    perMatchGoal(away, "goals_against")
  );

  if (home?.chances || away?.chances) {
    addRow(
      isNum(home?.chances?.xg_for) ? home.chances.xg_for.toFixed(2) : "\u2014",
      "Expected goals per match",
      isNum(away?.chances?.xg_for) ? away.chances.xg_for.toFixed(2) : "\u2014"
    );
    addRow(
      isNum(home?.chances?.xg_against) ? home.chances.xg_against.toFixed(2) : "\u2014",
      "Expected goals against per match",
      isNum(away?.chances?.xg_against) ? away.chances.xg_against.toFixed(2) : "\u2014"
    );
  }

  addRow(
    isNum(home?.rotation?.average_changes)
      ? home.rotation.average_changes.toFixed(1)
      : "\u2014",
    "Lineup changes per match",
    isNum(away?.rotation?.average_changes)
      ? away.rotation.average_changes.toFixed(1)
      : "\u2014"
  );

  card.append(compare);

  for (const team of [home, away].filter(Boolean)) {
    if (team.record) {
      const r = team.record;
      card.append(
        el(
          "p",
          "note",
          `${team.name}: Won ${r.won}, Drawn ${r.drawn}, Lost ${r.lost} \u2014 ${r.goals_for} goals scored, ${r.goals_against} conceded.`
        )
      );
    }
  }

  const lineupsNote = formatMatchCountNote(
    "Record and lineup changes",
    homeName,
    home?.matches_used,
    awayName,
    away?.matches_used
  );
  const throughSuffix = dataThrough ? ` Up to ${safeFormatDate(dataThrough)}.` : "";
  if (lineupsNote) {
    card.append(el("p", "note", `${lineupsNote}${throughSuffix}`));
  }

  const chancesNote = formatMatchCountNote(
    "Goals and expected goals per match",
    homeName,
    home?.chances?.matches,
    awayName,
    away?.chances?.matches
  );
  if (chancesNote) {
    card.append(el("p", "note", chancesNote));
  }

  section.append(card);

  if (home?.style || away?.style) {
    section.append(renderStyleCard(home, away, homeName, awayName));
  }

  return section;
}

function renderStyleCard(home, away, homeName, awayName) {
  const card = el("div", "card card-pad");
  card.append(el("h3", "card-title", "Playing style"));

  const styleNote = formatMatchCountNote(
    "Matches with full statistics",
    homeName,
    home?.style?.matches,
    awayName,
    away?.style?.matches
  );
  if (styleNote) {
    card.append(el("p", "note", styleNote));
  }

  const homeMeasures = home?.style?.measures ?? {};
  const awayMeasures = away?.style?.measures ?? {};
  const keys = Array.from(
    new Set([...Object.keys(homeMeasures), ...Object.keys(awayMeasures)])
  );

  const rows = keys.map((key) => {
    const hm = homeMeasures[key];
    const am = awayMeasures[key];
    const label = hm?.label || am?.label || key;
    const unit = hm?.unit || am?.unit;
    const homeVal = hm ? formatMeasure(hm.value, hm.unit) : "\u2014";
    const awayVal = am ? formatMeasure(am.value, am.unit) : "\u2014";

    let leagueVal = "\u2014";
    if (hm && am && isNum(hm.league) && isNum(am.league) && hm.league !== am.league) {
      leagueVal = `${formatMeasure(hm.league, hm.unit)} / ${formatMeasure(am.league, am.unit)}`;
    } else if (hm && isNum(hm.league)) {
      leagueVal = formatMeasure(hm.league, unit);
    } else if (am && isNum(am.league)) {
      leagueVal = formatMeasure(am.league, unit);
    }
    return [label, homeVal, awayVal, leagueVal];
  });

  card.append(
    buildTable(
      ["Measure", homeName, awayName, "League average"],
      rows,
      "Playing style against the league average",
      { textCols: [0] }
    )
  );
  return card;
}

function formationPair(home, away) {
  const pair = el("span");
  pair.append(
    el("span", "nowrap", home || "unknown"),
    " v ",
    el("span", "nowrap", away || "unknown")
  );
  return pair;
}

function renderHeadToHeadSection(meetings) {
  const section = el("section", "section");
  section.id = "head-to-head";
  section.setAttribute("aria-labelledby", "h2h-heading");

  const heading = el("h2", "section-title", "Head-to-head");
  heading.id = "h2h-heading";
  section.append(heading);

  const card = el("div", "card card-pad");
  if (!Array.isArray(meetings) || meetings.length === 0) {
    card.append(el("p", "note", "No earlier matches in our data."));
    section.append(card);
    return section;
  }

  const hasFormations = meetings.some(
    (m) => m.home_formation || m.away_formation
  );
  const rows = meetings.map((m) => {
    const hg = isNum(m.home_goals) ? m.home_goals : "\u2014";
    const ag = isNum(m.away_goals) ? m.away_goals : "\u2014";
    const cells = [
      safeFormatShortDate(m.date),
      `${m.home ?? "Unknown"} ${hg}\u2013${ag} ${m.away ?? "Unknown"}`,
    ];
    return hasFormations
      ? [...cells, formationPair(m.home_formation, m.away_formation)]
      : cells;
  });

  card.append(
    buildTable(
      hasFormations ? ["Date", "Match", "Formations"] : ["Date", "Match"],
      rows,
      "Head-to-head meetings",
      { textCols: [0, 1, 2] }
    )
  );
  section.append(card);
  return section;
}

function renderSubstitutionsSection(teams) {
  const section = el("section", "section");
  section.id = "substitutions";
  section.setAttribute("aria-labelledby", "substitutions-heading");

  const heading = el("h2", "section-title", "Substitutions and rotation");
  heading.id = "substitutions-heading";
  section.append(
    heading,
    el(
      "p",
      "section-note",
      "When each team makes changes, formations used, most used players, and goals by period."
    )
  );

  const pair = el("div", "pair");
  for (const team of teams) {
    const card = el("section", "card card-pad");
    const sideLabel = team.side === "home" ? "Home" : team.side === "away" ? "Away" : "";
    card.append(buildTeamCardHeader(team, sideLabel));

    const subs = team.substitutions;
    const facts = el("dl", "facts");
    const addFact = (label, value) => {
      const row = el("div", "fact");
      row.append(el("dt", null, label), el("dd", null, value));
      facts.append(row);
    };

    const firstMinText = !subs
      ? "No substitution data available"
      : isNum(subs.first_change_minute)
        ? `Minute ${subs.first_change_minute}`
        : "Not enough data";
    addFact("Average first substitution", firstMinText);

    const avgChangesText = isNum(team.rotation?.average_changes)
      ? team.rotation.average_changes.toFixed(1)
      : "Not enough data";
    addFact("Lineup changes per match", avgChangesText);
    card.append(facts);

    card.append(el("h4", "insight-group", "Common changes"));
    if (Array.isArray(subs?.common) && subs.common.length > 0) {
      const list = el("ul", "list");
      for (const change of subs.common) {
        const unit = change.times === 1 ? "time" : "times";
        list.append(
          el(
            "li",
            null,
            `${change.off ?? "Unknown"} off for ${change.on ?? "Unknown"} (${change.times ?? 0} ${unit})`
          )
        );
      }
      card.append(list);
    } else {
      card.append(el("p", "note", "No repeated substitution pairs recorded."));
    }

    // By game state (dense table inside details.more)
    const stateDetails = el("details", "more");
    stateDetails.append(el("summary", null, "Substitutions by game state"));
    if (Array.isArray(subs?.by_state) && subs.by_state.length > 0) {
      const rows = subs.by_state.map((row) => [
        row.state
          ? row.state.charAt(0).toUpperCase() + row.state.slice(1)
          : "\u2014",
        isNum(row.matches) ? String(row.matches) : "\u2014",
        isNum(row.substitutions) ? String(row.substitutions) : "\u2014",
        isNum(row.first_change_minute) ? `${row.first_change_minute}'` : "\u2014",
        isNum(row.goals_for_after) ? String(row.goals_for_after) : "\u2014",
        isNum(row.goals_against_after) ? String(row.goals_against_after) : "\u2014",
        isNum(row.minutes_after) ? String(row.minutes_after) : "\u2014",
      ]);
      stateDetails.append(
        buildTable(
          [
            "Game state",
            "Matches",
            "Subs",
            "First change",
            "Goals for after",
            "Goals against after",
            "Minutes after",
          ],
          rows,
          `${team.name || "Team"} substitutions by game state`,
          { textCols: [0] }
        )
      );
    } else {
      stateDetails.append(el("p", "note", "No substitution by game state data."));
    }
    card.append(stateDetails);

    // Formations used & Most used players (inside details.more)
    const squadDetails = el("details", "more");
    squadDetails.append(
      el("summary", null, "Formations used and most used players")
    );
    squadDetails.append(el("h4", "insight-group", "Formations used"));
    if (Array.isArray(team.formations) && team.formations.length > 0) {
      const rows = team.formations.map((f) => [
        f.formation || "unknown",
        isNum(f.matches) ? String(f.matches) : "\u2014",
        isNum(f.goals_for) ? String(f.goals_for) : "\u2014",
        isNum(f.goals_against) ? String(f.goals_against) : "\u2014",
      ]);
      squadDetails.append(
        buildTable(
          ["Formation", "Matches", "Goals for", "Goals against"],
          rows,
          `${team.name || "Team"} formations used`,
          { textCols: [0] }
        )
      );
    } else {
      squadDetails.append(el("p", "note", "No formation data available."));
    }

    squadDetails.append(el("h4", "insight-group", "Most used players"));
    if (
      Array.isArray(team.rotation?.most_used) &&
      team.rotation.most_used.length > 0
    ) {
      const list = el("ul", "list");
      for (const item of team.rotation.most_used) {
        const unit = item.starts === 1 ? "start" : "starts";
        list.append(
          el("li", null, `${item.player ?? "Unknown"} (${item.starts ?? 0} ${unit})`)
        );
      }
      squadDetails.append(list);
    } else {
      squadDetails.append(el("p", "note", "No player usage data available."));
    }
    card.append(squadDetails);

    // Goals by period (inside details.more)
    const periodDetails = el("details", "more");
    periodDetails.append(el("summary", null, "Goals by period"));
    if (Array.isArray(team.goals_by_period) && team.goals_by_period.length > 0) {
      const rows = team.goals_by_period.map((p) => [
        p.period || "\u2014",
        isNum(p.goals_for) ? String(p.goals_for) : "\u2014",
        isNum(p.goals_against) ? String(p.goals_against) : "\u2014",
      ]);
      periodDetails.append(
        buildTable(
          ["Period", "Goals scored", "Goals conceded"],
          rows,
          `${team.name || "Team"} goals by period`,
          { textCols: [0] }
        )
      );
    } else {
      periodDetails.append(el("p", "note", "No goal timing data available."));
    }
    card.append(periodDetails);

    pair.append(card);
  }
  section.append(pair);
  return section;
}

function renderAboutSection(data) {
  const section = el("section", "section");
  section.id = "about";
  section.setAttribute("aria-labelledby", "about-heading");

  const heading = el("h2", "section-title", "About");
  heading.id = "about-heading";
  section.append(heading);

  const lt = data.lineup_test;
  if (lt) {
    const testCard = el("div", "card card-pad");
    testCard.append(el("h3", "card-title", "Lineup prediction test"));
    if (isNum(lt.team_matches)) {
      testCard.append(
        el("p", "note", `Tested across ${lt.team_matches} team lineups.`)
      );
    }

    const facts = el("dl", "facts");
    if (isNum(lt.model_correct)) {
      const r1 = el("div", "fact");
      r1.append(
        el("dt", null, "Model average correct starters"),
        el("dd", null, `${lt.model_correct.toFixed(1)} / 11`)
      );
      facts.append(r1);
    }
    if (isNum(lt.same_as_last_correct)) {
      const r2 = el("div", "fact");
      r2.append(
        el("dt", null, "Same lineup as last match"),
        el("dd", null, `${lt.same_as_last_correct.toFixed(1)} / 11`)
      );
      facts.append(r2);
    }
    if (facts.hasChildNodes()) {
      testCard.append(facts);
    }

    if (isNum(lt.model_correct) && isNum(lt.same_as_last_correct)) {
      const outcome = compareLineupTest(
        lt.model_correct,
        lt.same_as_last_correct
      );
      let verdict;
      if (outcome === "model") {
        verdict =
          "The model predicted more starters correctly on average than repeating the same lineup as last match.";
      } else if (outcome === "same_as_last") {
        verdict =
          "Repeating the same lineup as last match predicted more starters correctly on average than the model.";
      } else {
        verdict =
          "The model and repeating the same lineup as last match tied on average correct starters.";
      }
      testCard.append(el("p", "note", verdict));
    }
    section.append(testCard);
  }

  const notesCard = el("div", "card card-pad");
  notesCard.append(el("h3", "card-title", "Notes"));
  if (data.data_through) {
    notesCard.append(
      el("p", "note", `Data through ${safeFormatDate(data.data_through)}.`)
    );
  }

  const notes = Array.isArray(data.notes)
    ? data.notes.filter((n) => n !== null && n !== undefined && n !== "")
    : [];
  if (notes.length === 0) {
    notesCard.append(el("p", "note", "No additional notes."));
  } else {
    const list = el("ul", "list list--notes");
    for (const note of notes) {
      list.append(el("li", null, String(note)));
    }
    notesCard.append(list);
  }
  section.append(notesCard);

  return section;
}

function orderTeams(teams) {
  if (!Array.isArray(teams) || teams.length === 0) {
    return [];
  }
  const home = teams.find((t) => t?.side === "home");
  const away = teams.find((t) => t?.side === "away" && t !== home);
  const rest = teams.filter((t) => t && t !== home && t !== away);
  return [home, away, ...rest].filter(Boolean);
}

function renderReport(data) {
  cleanupScrollSpy?.();
  cleanupScrollSpy = null;

  const match = data.match ?? {};
  const home = match.home || "Home";
  const away = match.away || "Away";
  const upcoming = data.kind === "upcoming";
  document.title = `${home} v ${away} — ${
    upcoming ? "Match Preview" : "Example Match Report"
  }`;

  const compCode = resolveCompetitionCode(match.competition, data.id || matchId);
  setActiveCompetition(compCode);
  updatedAtEl.textContent = formatUpdatedShort(data.generated_at);

  const teams = orderTeams(data.teams);
  const sections = [];

  if (teams.length > 0) {
    sections.push({
      id: "tactics",
      label: "Tactics",
      element: renderTacticsSection(teams),
    });
    sections.push({
      id: "lineups",
      label: "Lineups",
      element: renderLineupsSection(teams),
    });
    sections.push({
      id: "compare",
      label: "Compare",
      element: renderCompareSection(teams, data.data_through),
    });
  }

  sections.push({
    id: "head-to-head",
    label: "Head-to-head",
    element: renderHeadToHeadSection(data.head_to_head),
  });

  if (teams.length > 0) {
    sections.push({
      id: "substitutions",
      label: "Substitutions",
      element: renderSubstitutionsSection(teams),
    });
  }

  sections.push({
    id: "about",
    label: "About",
    element: renderAboutSection(data),
  });

  const subnav = renderSubnav(sections);
  const fragment = document.createDocumentFragment();
  fragment.append(buildBackLink(compCode), renderHero(data), subnav);
  for (const sec of sections) {
    fragment.append(sec.element);
  }

  appEl.replaceChildren(fragment);
  cleanupScrollSpy = setupScrollSpy(subnav, sections);
}

async function initPreview() {
  try {
    const response = await fetch("data/previews.json", { cache: "no-store" });
    if (response.status === 404) {
      renderUnknownMatch();
      return;
    }
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    const data = await response.json();
    const previews = Array.isArray(data?.previews) ? data.previews : [];
    const preview = previews.find((item) => item?.id === matchId);
    if (!preview) {
      renderUnknownMatch();
      return;
    }
    renderReport({ ...preview, generated_at: data.generated_at });
  } catch {
    renderStatusState(
      renderCommandMessage(
        "This preview could not be loaded. Run ",
        "python3 -m footy.preview",
        " to rebuild it."
      ),
      resolveCompetitionCode(null, matchId)
    );
  }
}

async function init() {
  try {
    const response = await fetch("data/report.json", { cache: "no-store" });
    if (response.status === 404) {
      renderMissingFile();
      return;
    }
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    const data = await response.json();
    if (!data || !data.match || !data.prediction || !Array.isArray(data.teams)) {
      throw new Error("Invalid report payload");
    }
    renderReport(data);
  } catch {
    renderBrokenFile();
  }
}

if (matchId) {
  initPreview();
} else {
  init();
}
