import {
  el,
  renderCommandMessage,
  renderPredictionStats,
  renderProbBar,
  renderTableWrap,
} from "./dom.js";
import {
  compareLineupTest,
  formatDate,
  formatGeneratedAt,
  formatShortDate,
  groupInsights,
  groupPlayersByPosition,
} from "./format.js";

const appEl = document.getElementById("app");
const titleEl = document.getElementById("report-title");
const subtitleEl = document.getElementById("report-subtitle");
const updatedAtEl = document.getElementById("updated-at");

const matchId = new URLSearchParams(window.location.search).get("match");

function renderUnknownMatch() {
  titleEl.textContent = "Match preview";
  appEl.replaceChildren(
    el("p", "status", "There is no preview for this match. It may have been played already, or its lineup data has not been collected yet.")
  );
}

function renderMissingFile() {
  appEl.replaceChildren(
    renderCommandMessage(
      "The example report has not been built yet. Run ",
      "python3 -m footy.report",
      " to generate it."
    )
  );
}

function renderBrokenFile() {
  appEl.replaceChildren(
    renderCommandMessage(
      "The example report could not be loaded because the file is unreadable or invalid. Run ",
      "python3 -m footy.report",
      " to rebuild it."
    )
  );
}

function buildTable(headers, rows, ariaLabel, { textCols = [] } = {}) {
  const table = el("table", "accuracy-table data-table");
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
      td.append(value); // text or an element; append never parses HTML
      row.append(td);
    });
    tbody.append(row);
  }
  table.append(thead, tbody);
  return renderTableWrap(table, ariaLabel);
}

function renderPreviewNote() {
  const banner = el("aside", "report-banner");
  banner.setAttribute("aria-label", "About this preview");
  banner.append(
    el("p", null, "This match has not been played yet. The lineups are our guesses from recent team sheets, and do not know about injuries.")
  );
  return banner;
}

function renderExampleNote(data) {
  const banner = el("aside", "report-banner");
  banner.setAttribute("aria-label", "Historical example note");
  const throughText = data.data_through ? formatDate(data.data_through) : "match day";
  banner.append(
    el(
      "p",
      null,
      `This is a past match. The report uses only matches played up to ${throughText}, and shows what the site could provide for upcoming games if current lineup and match-event data were available.`
    )
  );
  return banner;
}

function renderPredictionSection(data) {
  const section = el("section");
  section.setAttribute("aria-labelledby", "prediction-heading");

  const heading = el("h2", null, "Prediction");
  heading.id = "prediction-heading";
  section.append(heading);

  const pred = data.prediction;
  section.append(
    renderProbBar(pred.probs),
    renderPredictionStats(pred.likely_score, pred.expected_goals)
  );

  if (data.kind === "upcoming") {
    return section;
  }

  section.append(el("h3", null, "What happened"));
  if (data.actual) {
    const scoreText = `${data.match.home} ${data.actual.home_goals}\u2013${data.actual.away_goals} ${data.match.away}`;
    section.append(el("p", "actual-result", `Final score: ${scoreText}`));
  } else {
    section.append(el("p", "empty-message", "Final score is not available."));
  }

  return section;
}

// "4-4-2 v 4-2-3-1", which may wrap at the "v" but never inside a formation.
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
  const section = el("section");
  section.setAttribute("aria-labelledby", "h2h-heading");

  const heading = el("h2", null, "Head-to-head");
  heading.id = "h2h-heading";
  section.append(heading);

  if (!Array.isArray(meetings) || meetings.length === 0) {
    section.append(el("p", "empty-message", "No earlier matches in our data."));
    return section;
  }

  const hasFormations = meetings.some((m) => m.home_formation || m.away_formation);
  const rows = meetings.map((m) => {
    const cells = [
      formatShortDate(m.date),
      `${m.home} ${m.home_goals}\u2013${m.away_goals} ${m.away}`,
    ];
    return hasFormations
      ? [...cells, formationPair(m.home_formation, m.away_formation)]
      : cells;
  });
  section.append(
    buildTable(
      hasFormations ? ["Date", "Match", "Formations"] : ["Date", "Match"],
      rows,
      "Head-to-head meetings",
      { textCols: [0, 1, 2] }
    )
  );
  return section;
}

function renderLineupBlock(pl) {
  const wrap = el("div", "team-subblock");
  wrap.append(el("h3", null, "Predicted lineup"));

  if (!pl) {
    wrap.append(el("p", "empty-message", "No predicted lineup available."));
    return wrap;
  }

  wrap.append(
    el("p", "meta", `Predicted formation: ${pl.formation || "\u2014"}`)
  );

  const actualPlayers = Array.isArray(pl.actual?.players) ? pl.actual.players : null;
  const actualSet = actualPlayers ? new Set(actualPlayers) : null;

  const groups = groupPlayersByPosition(pl.players);
  if (groups.length === 0) {
    wrap.append(el("p", "empty-message", "No predicted players listed."));
  } else {
    const grid = el("div", "lineup-groups");
    for (const group of groups) {
      const box = el("div", "lineup-group");
      box.append(el("h4", "details-heading", group.label));
      const list = el("ul", "lineup-list");
      for (const player of group.players) {
        const li = el("li", "lineup-player");
        li.append(el("span", "player-name", player.name));
        if (player.starts !== undefined && player.starts !== null) {
          li.append(el("span", "player-starts", `(${player.starts} ${player.starts === 1 ? "start" : "starts"})`));
        }
        if (actualSet) {
          const started = actualSet.has(player.name);
          li.append(
            el(
              "span",
              `badge ${started ? "badge--win" : "badge--loss"}`,
              started ? "Started" : "Did not start"
            )
          );
        }
        list.append(li);
      }
      box.append(list);
      grid.append(box);
    }
    wrap.append(grid);
  }

  const comparison = el("div", "lineup-actual");
  if (pl.actual) {
    comparison.append(
      el(
        "p",
        "lineup-actual-formation",
        `Actual formation: ${pl.actual.formation || "\u2014"}`
      )
    );
    if (actualPlayers && actualPlayers.length > 0) {
      comparison.append(
        el("p", "meta", `Actual starters: ${actualPlayers.join(", ")}`)
      );
    }
  }

  if (pl.correct !== undefined && pl.correct !== null) {
    const counts = el("p", "lineup-scores");
    counts.append("Predicted lineup: ");
    counts.append(el("strong", null, `${pl.correct} / 11 correct`));
    if (pl.same_as_last_correct !== undefined && pl.same_as_last_correct !== null) {
      counts.append(" \u00b7 Same lineup as last match: ");
      counts.append(el("strong", null, `${pl.same_as_last_correct} / 11 correct`));
    }
    comparison.append(counts);
  }

  if (comparison.hasChildNodes()) {
    wrap.append(comparison);
  }
  return wrap;
}

function renderSubstitutionsBlock(subs) {
  const wrap = el("div", "team-subblock");
  wrap.append(el("h3", null, "Substitutions"));

  if (!subs) {
    wrap.append(el("p", "empty-message", "No substitution data available."));
    return wrap;
  }

  const firstMinText =
    subs.first_change_minute !== null && subs.first_change_minute !== undefined
      ? `Average first substitution: minute ${subs.first_change_minute}`
      : "Average first substitution: not enough data";
  wrap.append(el("p", "meta", firstMinText));

  if (Array.isArray(subs.by_state) && subs.by_state.length > 0) {
    const rows = subs.by_state.map((row) => [
      row.state ? row.state.charAt(0).toUpperCase() + row.state.slice(1) : "\u2014",
      String(row.matches),
      String(row.substitutions),
      row.first_change_minute !== null && row.first_change_minute !== undefined
        ? `${row.first_change_minute}'`
        : "\u2014",
      String(row.goals_for_after),
      String(row.goals_against_after),
      String(row.minutes_after),
    ]);
    wrap.append(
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
        "Substitutions by game state",
        { textCols: [0] }
      )
    );
  } else {
    wrap.append(el("p", "empty-message", "No substitution by game state data."));
  }

  wrap.append(el("h4", "details-heading", "Common changes"));
  if (Array.isArray(subs.common) && subs.common.length > 0) {
    const list = el("ul", "compact-list");
    for (const change of subs.common) {
      const unit = change.times === 1 ? "time" : "times";
      list.append(
        el("li", null, `${change.off} off for ${change.on} (${change.times} ${unit})`)
      );
    }
    wrap.append(list);
  } else {
    wrap.append(el("p", "details-empty", "No repeated substitution pairs recorded."));
  }

  return wrap;
}

function renderChancesBlock(chances) {
  const wrap = el("div", "team-subblock");
  wrap.append(el("h3", null, "Chance quality"));
  const unit = chances.matches === 1 ? "match" : "matches";
  wrap.append(el("p", "meta", `Average per match over the last ${chances.matches} league ${unit}.`));
  const rows = [
    ["Attack", chances.goals_for.toFixed(1), chances.xg_for.toFixed(1)],
    ["Defence (conceded)", chances.goals_against.toFixed(1), chances.xg_against.toFixed(1)],
  ];
  wrap.append(
    buildTable(["Part of the game", "Goals", "Expected goals (xG)"], rows, "Goals and expected goals", { textCols: [0] })
  );
  return wrap;
}

function formatMeasure(value, unit) {
  return unit === "percent" ? `${Math.round(value * 100)}%` : value.toFixed(1);
}

function renderStyleBlock(style) {
  const wrap = el("div", "team-subblock");
  wrap.append(el("h3", null, "Playing style"));
  wrap.append(el("p", "meta", `Based on ${style.matches} matches with full statistics.`));
  const rows = Object.values(style.measures).map((m) => [
    m.label,
    formatMeasure(m.value, m.unit),
    formatMeasure(m.league, m.unit),
  ]);
  wrap.append(
    buildTable(["Measure", "Team", "League average"], rows, "Playing style against the league average", { textCols: [0] })
  );
  return wrap;
}

function renderTeamSection(team, dataThrough) {
  const section = el("section", "team-section");
  const sideLabel = team.side === "home" ? "Home" : "Away";
  const heading = el("h2", null, `${team.name} (${sideLabel})`);
  heading.id = `team-${team.side}-heading`;
  section.setAttribute("aria-labelledby", heading.id);
  section.append(heading);

  const throughText = dataThrough ? `, up to ${formatDate(dataThrough)}` : "";
  section.append(
    el("p", "meta", `Based on ${team.matches_used} matches${throughText}.`)
  );

  // Record
  section.append(el("h3", null, "Record"));
  if (team.record) {
    const r = team.record;
    section.append(
      el(
        "p",
        "team-record",
        `Won ${r.won}, Drawn ${r.drawn}, Lost ${r.lost} \u2014 ${r.goals_for} goals scored, ${r.goals_against} conceded.`
      )
    );
  } else {
    section.append(el("p", "empty-message", "No record available."));
  }

  if (team.chances) {
    section.append(renderChancesBlock(team.chances));
  }
  if (team.style) {
    section.append(renderStyleBlock(team.style));
  }

  // Formations used
  section.append(el("h3", null, "Formations used"));
  if (Array.isArray(team.formations) && team.formations.length > 0) {
    const rows = team.formations.map((f) => [
      f.formation,
      String(f.matches),
      String(f.goals_for),
      String(f.goals_against),
    ]);
    section.append(
      buildTable(
        ["Formation", "Matches", "Goals for", "Goals against"],
        rows,
        `${team.name} formations used`,
        { textCols: [0] }
      )
    );
  } else {
    section.append(el("p", "empty-message", "No formation data available."));
  }

  // Rotation
  section.append(el("h3", null, "Rotation"));
  if (team.rotation) {
    if (
      team.rotation.average_changes !== null &&
      team.rotation.average_changes !== undefined
    ) {
      section.append(
        el(
          "p",
          "meta",
          `Average lineup changes per match: ${team.rotation.average_changes.toFixed(1)}`
        )
      );
    }
    if (Array.isArray(team.rotation.most_used) && team.rotation.most_used.length > 0) {
      const list = el("ul", "compact-list");
      for (const item of team.rotation.most_used) {
        const unit = item.starts === 1 ? "start" : "starts";
        list.append(el("li", null, `${item.player} (${item.starts} ${unit})`));
      }
      section.append(list);
    } else {
      section.append(el("p", "empty-message", "No player usage data available."));
    }
  } else {
    section.append(el("p", "empty-message", "No rotation data available."));
  }

  // Predicted lineup
  section.append(renderLineupBlock(team.predicted_lineup));

  // Substitutions
  section.append(renderSubstitutionsBlock(team.substitutions));

  // Goals by period
  section.append(el("h3", null, "Goals by period"));
  if (Array.isArray(team.goals_by_period) && team.goals_by_period.length > 0) {
    const rows = team.goals_by_period.map((p) => [
      p.period,
      String(p.goals_for),
      String(p.goals_against),
    ]);
    section.append(
      buildTable(
        ["Period", "Goals scored", "Goals conceded"],
        rows,
        `${team.name} goals by period`,
        { textCols: [0] }
      )
    );
  } else {
    section.append(el("p", "empty-message", "No goal timing data available."));
  }

  // Insights
  section.append(el("h3", null, "Insights"));
  const grouped = groupInsights(team.insights);
  if (grouped.length === 0) {
    section.append(el("p", "empty-message", "No insights recorded."));
  } else {
    for (const group of grouped) {
      section.append(el("h4", "details-heading", group.title));
      const list = el("ul", "insight-list");
      for (const insight of group.items) {
        const li = el("li", "insight-item");
        if (insight.condition) {
          li.append(el("p", "insight-condition", `Condition: ${insight.condition}`));
        }
        li.append(el("p", "insight-text", insight.text));
        const unit = insight.sample === 1 ? "match" : "matches";
        li.append(
          el(
            "p",
            "insight-meta",
            `${insight.evidence} \u2014 based on ${insight.sample} ${unit}`
          )
        );
        list.append(li);
      }
      section.append(list);
    }
  }

  return section;
}

function renderLineupTestSection(lineupTest) {
  if (!lineupTest) {
    return null;
  }

  const section = el("section");
  section.setAttribute("aria-labelledby", "lineup-test-heading");

  const heading = el("h2", null, "Lineup prediction test");
  heading.id = "lineup-test-heading";
  section.append(heading);

  section.append(
    el("p", "meta", `Tested across ${lineupTest.team_matches} team lineups.`)
  );

  const stats = el("p", "lineup-scores");
  stats.append("Model average correct starters: ");
  stats.append(el("strong", null, `${lineupTest.model_correct.toFixed(1)} / 11`));
  stats.append(" \u00b7 Same lineup as last match: ");
  stats.append(
    el("strong", null, `${lineupTest.same_as_last_correct.toFixed(1)} / 11`)
  );
  section.append(stats);

  const outcome = compareLineupTest(
    lineupTest.model_correct,
    lineupTest.same_as_last_correct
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
  section.append(el("p", "brier-summary", verdict));

  return section;
}

function renderNotesSection(notes) {
  const section = el("section");
  section.setAttribute("aria-labelledby", "notes-heading");

  const heading = el("h2", null, "Notes");
  heading.id = "notes-heading";
  section.append(heading);

  if (!Array.isArray(notes) || notes.length === 0) {
    section.append(el("p", "empty-message", "No additional notes."));
    return section;
  }

  const list = el("ul", "compact-list");
  for (const note of notes) {
    list.append(el("li", null, note));
  }
  section.append(list);
  return section;
}

function renderReport(data) {
  const match = data.match;
  const matchTitle = `${match.home} vs ${match.away}`;
  const upcoming = data.kind === "upcoming";
  document.title = `${matchTitle} — ${upcoming ? "Match Preview" : "Example Match Report"}`;
  titleEl.textContent = matchTitle;

  const seasonPart = match.season ? ` (${match.season})` : "";
  subtitleEl.textContent = `${match.competition}${seasonPart} \u00b7 ${formatDate(match.date)}`;
  updatedAtEl.textContent = formatGeneratedAt(data.generated_at);

  const fragment = document.createDocumentFragment();
  fragment.append(
    upcoming ? renderPreviewNote() : renderExampleNote(data),
    renderPredictionSection(data),
    renderHeadToHeadSection(data.head_to_head)
  );

  if (Array.isArray(data.teams)) {
    for (const team of data.teams) {
      fragment.append(renderTeamSection(team, data.data_through));
    }
  }

  const lineupTestSection = renderLineupTestSection(data.lineup_test);
  if (lineupTestSection) {
    fragment.append(lineupTestSection);
  }

  fragment.append(renderNotesSection(data.notes));
  appEl.replaceChildren(fragment);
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
    const preview = data.previews.find((item) => item.id === matchId);
    if (!preview) {
      renderUnknownMatch();
      return;
    }
    renderReport({ ...preview, generated_at: data.generated_at });
  } catch {
    appEl.replaceChildren(
      renderCommandMessage("This preview could not be loaded. Run ", "python3 -m footy.preview", " to rebuild it.")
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
