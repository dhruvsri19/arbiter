"""Reads cached match details and works out how a team has been playing.

Everything here is counting: who started, who came on at what score, when the
goals went in. footy/report.py turns the numbers into sentences.

Only the functions under "Reading the cache" touch files. The rest take a list
of matches, oldest first, so they can only know what they are given.
"""
import json
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment

from footy.collect import FINISHED, LA_LIGA, RECENT_MATCHES, SEASONS, teams_of

PERIODS = ["0-15", "16-30", "31-45", "46-60", "61-75", "76-90"]
STATES = ["winning", "drawing", "losing"]
FULL_TIME = 90
COMMON_CHANGES = 5     # list at most this many repeated substitutions...
MIN_TIMES_COMMON = 2   # ...and once is not a habit
MOST_USED = 11

# Chosen by judgement, before looking at any result, and not tuned: there are
# far too few matches to tune on without fooling ourselves.
START_HALF_LIFE = 4        # a start this many matches ago counts half
SQUAD_WINDOW = 2           # in neither of the last 2 squads: assume unavailable
MIN_TEST_HISTORY = 5       # lineup_test needs this many earlier matches

RED_CARDS = {"red card", "second yellow card"}


class CacheError(Exception):
    """The cache is missing something the report cannot do without."""


@dataclass(frozen=True)
class Player:
    id: int
    name: str
    position: str  # G, D, M or F, as listed for that match


@dataclass(frozen=True)
class Lineup:
    formation: str | None
    starters: tuple
    bench: tuple


@dataclass(frozen=True)
class Goal:
    team: int
    minute: int
    order: int  # place in the match's event list, which settles ties


@dataclass(frozen=True)
class Change:
    team: int
    minute: int
    order: int
    off: int
    on: int


@dataclass(frozen=True)
class Match:
    id: int
    kickoff: str
    season: int
    home: int
    away: int
    lineups: dict      # team id -> Lineup
    goals: tuple
    changes: tuple
    sent_off: frozenset  # player ids
    stats: dict        # team id -> {name: number}; empty if not downloaded

    def opponent(self, team):
        return self.away if team == self.home else self.home

    def score(self, team, before=float("inf")):
        """(goals for, goals against), optionally only before an event."""
        ours = sum(g.team == team for g in self.goals if g.order < before)
        total = sum(g.order < before for g in self.goals)
        return ours, total - ours


# ---------------------------------------------------------------- Reading the cache

def load_fixtures(cache):
    """Every listed match of all seasons, oldest first."""
    fixtures = []
    for season in SEASONS:
        file = cache / f"fixtures_{LA_LIGA}_{season}.json"
        try:
            fixtures += json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise CacheError(f"could not read {file.name}: {type(error).__name__}") from error
    try:
        for fixture in fixtures:  # fail here, with a clear message, not later
            teams_of(fixture), fixture["fixture"]["id"], fixture["fixture"]["status"]["short"]
            fixture["goals"]["home"], fixture["goals"]["away"], fixture["league"]["season"]
        return sorted(fixtures, key=lambda f: f["fixture"]["date"])
    except (KeyError, TypeError) as error:
        raise CacheError("the fixtures files are not in the expected format") from error


def finished(fixtures):
    """Drops postponed and abandoned matches, which have no proper result."""
    return [f for f in fixtures if f["fixture"]["status"]["short"] in FINISHED
            and None not in (f["goals"]["home"], f["goals"]["away"])]


def read_detail(cache, kind, number):
    """One saved answer, or None if it is not downloaded, damaged or empty.

    An empty list is how the API says it has no details for a match.
    """
    try:
        return json.loads((cache / kind / f"{number}.json").read_text(encoding="utf-8")) or None
    except (OSError, ValueError):
        return None


def parse_formation(text):
    """'4-2-3-1' -> {"G": 1, "D": 4, "M": 5, "F": 1}, or None if unusable.

    The first line is the defence, the last the attack, the rest midfield.
    """
    try:
        lines = [int(part) for part in text.split("-")]
    except (AttributeError, ValueError):
        return None
    if len(lines) < 3 or sum(lines) != 10 or min(lines) < 1:
        return None
    return {"G": 1, "D": lines[0], "M": sum(lines[1:-1]), "F": lines[-1]}


def parse_lineup(raw):
    def players(rows):
        found = [row["player"] for row in rows or []]
        return tuple(Player(p["id"], p["name"], p.get("pos") or "M") for p in found if p["id"])

    formation = raw.get("formation")
    return Lineup(formation if parse_formation(formation) else None,
                  players(raw.get("startXI")), players(raw.get("substitutes")))


def parse_lineups(raw):
    """{team id: Lineup}. Raises ValueError unless both teams have a full XI."""
    lineups = {entry["team"]["id"]: parse_lineup(entry) for entry in raw}
    if len(lineups) != 2 or any(len({p.id for p in line.starters}) != 11 for line in lineups.values()):
        raise ValueError("incomplete lineups")
    return lineups


def parse_events(raw):
    """(goals, changes, ids of players sent off)."""
    def when(event):
        # Stoppage time is 45 plus extra, so 45+3 comes before 46.
        return event["time"]["elapsed"] or 0, event["time"].get("extra") or 0

    goals, changes, sent_off = [], [], set()
    # sorted() keeps the original order of events with the same time.
    for order, event in enumerate(sorted(raw, key=when)):
        team, detail = event["team"]["id"], (event["detail"] or "").lower()
        # A card can be dated before kickoff (-5), and 90+4 belongs to minute 90.
        minute = min(max(when(event)[0], 0), FULL_TIME)
        if event["type"] == "Goal" and detail != "missed penalty":
            # An own goal is already listed under the side that benefits.
            goals.append(Goal(team, minute, order))
        elif event["type"] == "subst":
            changes.append(Change(team, minute, order, event["player"]["id"], event["assist"]["id"]))
        elif event["type"] == "Card" and detail in RED_CARDS:
            sent_off.add(event["player"]["id"])
    return tuple(goals), tuple(changes), frozenset(sent_off)


def parse_stats(raw):
    """{team id: {statistic: number}}. '76%' becomes 76.0; blanks are dropped."""
    result = {}
    for entry in raw or []:
        numbers = {}
        for item in entry["statistics"]:
            try:
                numbers[item["type"]] = float(str(item["value"]).rstrip("%"))
            except ValueError:
                pass
        result[entry["team"]["id"]] = numbers
    return result


def load_match(cache, fixture):
    """A Match, or None if its lineups or events are not downloaded.

    Raises ValueError if they are there but cannot be trusted.
    """
    number = fixture["fixture"]["id"]
    raw_lineups, raw_events = (read_detail(cache, kind, number) for kind in ("lineups", "events"))
    if raw_lineups is None or raw_events is None:
        return None
    return build_match(fixture, raw_lineups, raw_events, read_detail(cache, "statistics", number))


def build_match(fixture, raw_lineups, raw_events, raw_stats=None):
    """A Match from API-Football's answers. Raises ValueError if they can't be trusted."""
    number = fixture["fixture"]["id"]
    home, away = fixture["teams"]["home"]["id"], fixture["teams"]["away"]["id"]
    try:
        lineups = parse_lineups(raw_lineups)
        goals, changes, sent_off = parse_events(raw_events)
        if set(lineups) != {home, away}:
            raise ValueError("lineups of other teams")
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("unreadable details") from error
    try:
        stats = parse_stats(raw_stats)
    except (KeyError, TypeError, AttributeError):
        stats = {}  # nice to have, so not worth losing the match over
    match = Match(number, fixture["fixture"]["date"], fixture["league"]["season"],
                  home, away, lineups, goals, changes, sent_off, stats)
    # Every score in this module is rebuilt from the events. If they don't add
    # up to the final score, the state at each substitution can't be trusted.
    if match.score(home) != (fixture["goals"]["home"], fixture["goals"]["away"]):
        raise ValueError("goals in the events do not add up to the final score")
    return match


def load_history(cache, fixtures):
    """(usable matches, [(fixture, why it was left out)]) for these fixtures."""
    matches, left_out = [], []
    for fixture in finished(fixtures):
        try:
            match = load_match(cache, fixture)
        except ValueError as error:
            left_out.append((fixture, str(error)))
        else:
            if match:
                matches.append(match)
    return matches, left_out


# ---------------------------------------------------------------- Describing a team

def recent(matches, team, count=RECENT_MATCHES):
    return [m for m in matches if team in (m.home, m.away)][-count:]


def previous_ids(fixtures):
    """{(team, match id): id of that team's league match before it}.

    Taken from the full fixture list, so we notice when a match is not cached.
    """
    last, previous = {}, {}
    for fixture in finished(fixtures):
        for team in teams_of(fixture):
            previous[team, fixture["fixture"]["id"]] = last.get(team)
            last[team] = fixture["fixture"]["id"]
    return previous


def result_of(goals_for, goals_against):
    return "won" if goals_for > goals_against else "lost" if goals_for < goals_against else "drawn"


def state_of(goals_for, goals_against):
    return {"won": "winning", "drawn": "drawing", "lost": "losing"}[result_of(goals_for, goals_against)]


def record(matches, team):
    scores = [m.score(team) for m in matches]
    results = Counter(result_of(*score) for score in scores)
    return {"won": results["won"], "drawn": results["drawn"], "lost": results["lost"],
            "goals_for": sum(s[0] for s in scores), "goals_against": sum(s[1] for s in scores)}


def formations(matches, team):
    groups = defaultdict(list)
    for match in matches:
        groups[match.lineups[team].formation or "unknown"].append(match)
    rows = []
    for formation, played in groups.items():
        total = record(played, team)
        rows.append({"formation": formation, "matches": len(played),
                     "goals_for": total["goals_for"], "goals_against": total["goals_against"]})
    return sorted(rows, key=lambda row: (-row["matches"], row["formation"]))


def starter_ids(match, team):
    return {p.id for p in match.lineups[team].starters}


def names_of(matches):
    """{player id: name}, using the latest lineup, because spellings vary."""
    return {p.id: p.name for match in matches for line in match.lineups.values()
            for p in line.bench + line.starters}


def rotation(matches, team, previous, names):
    # Counting changes across a missing match would overstate the rotation.
    changes = [11 - len(starter_ids(before, team) & starter_ids(after, team))
               for before, after in zip(matches, matches[1:]) if previous.get((team, after.id)) == before.id]
    starts = Counter(player for match in matches for player in starter_ids(match, team))
    ranked = sorted(starts.items(), key=lambda item: (-item[1], names[item[0]]))
    return {"average_changes": round(statistics.mean(changes), 1) if changes else None,
            "most_used": [{"player": names[player], "starts": count} for player, count in ranked[:MOST_USED]]}


def mean_minute(minutes):
    return round(statistics.mean(minutes)) if minutes else None


def substitutions(matches, team, names):
    first_changes, pairs = [], Counter()
    in_state = {state: [] for state in STATES}  # one row per match with a change
    for match in matches:
        ours = [c for c in match.changes if c.team == team]
        if ours:
            first_changes.append(ours[0].minute)
        pairs.update((c.off, c.on) for c in ours if c.off and c.on)
        by_state = defaultdict(list)
        for change in ours:
            by_state[state_of(*match.score(team, before=change.order))].append(change)
        final = match.score(team)
        for state, changes in by_state.items():
            first = changes[0]
            then = match.score(team, before=first.order)
            in_state[state].append((len(changes), first.minute, final[0] - then[0],
                                    final[1] - then[1], FULL_TIME - first.minute))
    by_state = []
    for state, rows in in_state.items():
        if rows:
            counts, minutes, scored, conceded, left = zip(*rows)
            by_state.append({"state": state, "matches": len(rows), "substitutions": sum(counts),
                             "first_change_minute": mean_minute(minutes),
                             "goals_for_after": sum(scored), "goals_against_after": sum(conceded),
                             "minutes_after": sum(left)})
    common = sorted(((names.get(off, "Unknown"), names.get(on, "Unknown"), times)
                     for (off, on), times in pairs.items() if times >= MIN_TIMES_COMMON),
                    key=lambda row: (-row[2], row[0], row[1]))
    return {"first_change_minute": mean_minute(first_changes), "by_state": by_state,
            "common": [{"off": off, "on": on, "times": times}
                       for off, on, times in common[:COMMON_CHANGES]]}


def period_of(minute):
    """Minutes 1-15 are the first period, 16-30 the second, and so on."""
    return PERIODS[(max(minute, 1) - 1) // 15]


def goals_by_period(matches, team):
    ours, theirs = Counter(), Counter()
    for match in matches:
        for goal in match.goals:
            (ours if goal.team == team else theirs)[period_of(goal.minute)] += 1
    return [{"period": p, "goals_for": ours[p], "goals_against": theirs[p]} for p in PERIODS]


def key_facts(matches, team):
    """The numbers behind the insights that are not shown elsewhere."""
    trailed = [m for m in matches if any(
        state_of(*m.score(team, before=g.order + 1)) == "losing" for g in m.goals)]
    with_stats = [m for m in matches if all(
        "expected_goals" in m.stats.get(side, {}) for side in (m.home, m.away))]
    narrow = sum(m.score(team)[0] - m.score(team)[1] == 1 for m in with_stats)
    changed_ahead = [m for m in matches if any(
        c.team == team and state_of(*m.score(team, before=c.order)) == "winning" for c in m.changes)]
    facts = {"won_after_changing_ahead": record(changed_ahead, team)["won"],
             "trailed": len(trailed), "won_after_trailing": record(trailed, team)["won"],
             "stats_matches": len(with_stats), "xg_wins": record(with_stats, team)["won"],
             "xg_one_goal_wins": narrow}
    if with_stats:
        facts["xg_for"] = statistics.mean(m.stats[team]["expected_goals"] for m in with_stats)
        facts["xg_against"] = statistics.mean(
            m.stats[m.opponent(team)]["expected_goals"] for m in with_stats)
    return facts


# ---------------------------------------------------------------- Guessing the lineup

def recency_weights(count):
    """Weight of each match, oldest first; the latest has weight 1."""
    return [0.5 ** (age / START_HALF_LIFE) for age in range(count - 1, -1, -1)]


def choose_formation(matches, team):
    """The formation with the most recent use, or None if none is recorded."""
    use = Counter()
    for match, weight in zip(matches, recency_weights(len(matches))):
        if match.lineups[team].formation:
            use[match.lineups[team].formation] += weight
    return max(use, key=use.get) if use else None


def places_to_fill(matches, team, formation):
    """How many G, D, M and F to pick, e.g. {"G": 1, "D": 4, "M": 5, "F": 1}.

    Copied from the last time the team used this formation, because the source
    lists the "2" of a 3-4-2-1 as forwards but the "3" of a 4-2-3-1 as midfielders.
    """
    for match in reversed(matches):
        line = match.lineups[team]
        places = Counter(p.position for p in line.starters)
        if line.formation == formation and places["G"] == 1:
            return places
    return parse_formation(formation or "4-3-3")


def unavailable(matches, team, last_match_is_known):
    """Players to leave out: sent off last time, or missing from recent squads.

    A red card normally brings a ban for the next league match. A player in
    neither of the last two squads is probably injured. The data doesn't say
    why, so this is an assumption.
    """
    squads = [{p.id for p in m.lineups[team].starters + m.lineups[team].bench} for m in matches]
    out = set().union(*squads) - set().union(*squads[-SQUAD_WINDOW:])
    return out | matches[-1].sent_off if last_match_is_known else out


def predict_lineup(matches, team, last_match_is_known=True):
    """(formation, [(player id, position)]) from a team's earlier matches.

    Each start is worth its recency weight. We then pick the eleven with the
    highest total that fits the formation, using players only where they have
    been listed. Choosing all eleven together matters: taking the best player
    for one position at a time can use up someone needed elsewhere.
    """
    starts, positions = Counter(), defaultdict(Counter)
    for match, weight in zip(matches, recency_weights(len(matches))):
        line = match.lineups[team]
        for player in line.starters:
            starts[player.id] += weight
            positions[player.id][player.position] += weight
        for player in line.bench:
            positions[player.id][player.position] += 0  # known position, no credit

    formation = choose_formation(matches, team)
    needed = places_to_fill(matches, team, formation)
    slots = [position for position in "GDMF" for _ in range(needed[position])]
    out = unavailable(matches, team, last_match_is_known)
    players = sorted(positions)

    def value(player, slot):
        score = starts[player]
        # Between equal totals, prefer the position he has started in most.
        score += 0.01 * positions[player][slot]
        # Penalties far bigger than any score: break these rules only if there
        # is no other way to name eleven. A stand-in goalkeeper is the last resort.
        if player in out:
            score -= 100
        if slot not in positions[player]:
            score -= 10_000 if "G" in (slot, *positions[player]) else 1_000
        return score

    rows, columns = linear_sum_assignment(
        np.array([[value(player, slot) for player in players] for slot in slots]), maximize=True)
    return formation, [(players[c], slots[r]) for r, c in zip(rows, columns)]


def lineup_test(matches, previous):
    """How many of eleven starters do we get right, against 'same as last time'?

    Replays the past: each lineup is guessed from that team's earlier matches
    of the same season. Skips matches where the team's previous league match is
    not cached, because then neither method would have its fair starting point.
    """
    ours, same = [], []
    earlier = defaultdict(list)
    for match in matches:  # oldest first, so `earlier` never holds the future
        for team in (match.home, match.away):
            past = earlier[team, match.season]
            if len(past) >= MIN_TEST_HISTORY and previous.get((team, match.id)) == past[-1].id:
                real = starter_ids(match, team)
                _, guess = predict_lineup(past[-RECENT_MATCHES:], team)
                ours.append(len(real & {player for player, _ in guess}))
                same.append(len(real & starter_ids(past[-1], team)))
            past.append(match)
    if not ours:
        return None
    return {"team_matches": len(ours), "model_correct": round(statistics.mean(ours), 2),
            "same_as_last_correct": round(statistics.mean(same), 2)}
