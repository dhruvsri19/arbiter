"""Suggests a lineup for each team of each upcoming fixture.

    python3 -m footy.lineups [--predictions FILE] [--out FILE] [--cache DIR]
    python3 -m footy.lineups --check     # how often is it right?

Run footy.build (fixtures) and footy.collect_lineups (past lineups) first.
docs/lineups.md explains the method and how well it does.

The idea: every past start earns a player credit for the place he played in,
and recent starts earn more. The suggested eleven is the one with the most
credit when all eleven places are filled together. It is what the coach's own
choices point to, so a player who has never been listed can never appear. The
published injury lists (footy/injuries.py) then say who can't play, or could return.

Teams are identified by name here, and players by the number their source gives
them. The two sources number players differently, so a team only ever uses one.
"""
import argparse
import json
import statistics
import sys
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

import data
from footy import collect_lineups, highlightly, injuries, tactics
from footy.build import DEFAULT_OUT as PREDICTIONS
from footy.build import write_atomically
from footy.collect import CACHE, RECENT_MATCHES
from footy.preview import match_id

DEFAULT_OUT = PREDICTIONS.with_name("lineups.json")
CHAMPIONS_LEAGUE = "Champions League"

# Chosen by judgement, not tuned: there are too few matches to tune on.
UNKNOWN_PLACE_CREDIT = 0.5  # what a start is worth anywhere if we don't know the place
MAX_SPACING = 0.3        # neighbours in a line are at most this far apart (0 to 1 is the pitch's width)
CLOSE_CALL = 1.0         # a gap smaller than one start last match is a close call
MAX_CONTESTS = 3
CLEARLY_MORE_STARTS = 2  # what a player with old injury news needs over a fit one

LOW_MATCHES = 3          # fewer matches than this: confidence is low
GOOD_MATCHES = 5         # good confidence needs this many matches...
GOOD_SHARE = 0.7         # ...in which the eleven started this often...
GOOD_DAYS = 14           # ...the last of them at most this many days before...
MAX_ABSENCES = 1         # ...with no more missing players than this

REGULAR_STARTS = 2       # a missing player is worth a mention from this many starts
MAX_ADVICE = 3
MAX_NEWS = 6
WEAK_EVIDENCE = 5        # under this many matches we say so
MIN_FORMATION_MATCHES = 3
MIN_POINTS_GAP = 1.0     # points a match between two formations
MIN_CHANGE_COUNTS = 3    # pairs of matches in a row, to call a team settled or not
SETTLED, ROTATING = 2, 5  # changes a match
MIN_BENCH_GOALS = 2      # goals and assists after coming on, in this many matches or more


@dataclass(frozen=True)
class Game:
    """One past match. Everything in it is keyed by team name."""
    match: tactics.Match
    competition: str
    goals: dict       # team -> final goals
    places: dict      # team -> {player id: (line, slot)}, empty if the source gave none
    came_on: dict     # team -> {player ids}
    bench_goals: dict  # team -> Counter of goals and assists by players who came on
    has_events: bool  # False: red cards and substitutes are unknown

    @property
    def day(self):
        return self.match.kickoff[:10]

    def points(self, team):
        ours, theirs = self.goals[team], self.goals[self.match.opponent(team)]
        return 3 if ours > theirs else 1 if ours == theirs else 0


@dataclass(frozen=True)
class Source:
    name: str
    competition: str
    fixtures: list  # every finished match, downloaded or not, oldest first
    games: list     # the ones with lineups, oldest first

    def teams(self):
        return {team for f in self.fixtures for team in collect_lineups.names_in(f)}


# ---------------------------------------------------------------- Reading a match

def read_places(side):
    """{player id: (line, slot)} for a full eleven, or {} if any place is missing.

    Line 1 is the goalkeeper and the highest line the attack. Slot 1 is the
    team's own left. Both sources count this way: see docs/lineups.md.
    """
    try:
        grid = {row["player"]["id"]: tuple(int(n) for n in row["player"]["grid"].split(":")) for row in side["startXI"]}
    except (AttributeError, KeyError, ValueError):
        return {}
    lines = defaultdict(list)
    for player, (line, slot) in sorted(grid.items(), key=lambda item: item[1]):
        lines[line].append(player)
    if len(set(grid.values())) != 11 or len(lines.get(1, [])) != 1:
        return {}
    # Numbered afresh, so that a gap in the source's numbers does no harm.
    return {player: (line, slot) for line, number in enumerate(sorted(lines), 1)
            for slot, player in enumerate(lines[number], 1)}


def shape_of(places):
    """The formation these places draw, such as '4-2-3-1'."""
    sizes = Counter(line for line, _ in places.values())
    return "-".join(str(sizes[line]) for line in sorted(sizes) if line > 1)


def read_bench(events, team_of):
    """({team: players who came on}, {team: Counter of their goals and assists})."""
    came_on, bench_goals = defaultdict(set), defaultdict(Counter)
    for event in events:
        if event["type"] == "subst" and event["assist"]["id"]:
            came_on[team_of[event["team"]["id"]]].add(event["assist"]["id"])
    for event in events:
        if event["type"] == "Goal" and (event["detail"] or "").lower() not in ("own goal", "missed penalty"):
            team = team_of[event["team"]["id"]]
            bench_goals[team].update({event["player"]["id"], event["assist"]["id"]} & came_on[team])
    return dict(came_on), dict(bench_goals)


def build_game(fixture, raw_lineups, raw_events, competition):
    """A Game from answers in API-Football's shape. ValueError if the lineups are unusable.

    Both sources list the home side first, which is how we know whose is whose.
    """
    try:
        names = [fixture["teams"][side]["name"] for side in ("home", "away")]
        team_of = {side["team"]["id"]: name for side, name in zip(raw_lineups, names)}
        if len(raw_lineups) != 2 or len(team_of) != 2:
            raise ValueError("not two teams")
        places = {name: read_places(side) for side, name in zip(raw_lineups, names)}
        # The drawing is what we predict from, so it also names the formation.
        lineups = [{**side, "team": {"id": name},
                    "formation": shape_of(places[name]) if places[name] else side["formation"]}
                   for side, name in zip(raw_lineups, names)]
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("unreadable lineups") from error
    fixture = {**fixture, "teams": {side: {"id": name} for side, name in zip(("home", "away"), names)}}
    match = None
    if raw_events:
        try:
            events = [{**e, "team": {"id": team_of[e["team"]["id"]]}} for e in raw_events]
            match = tactics.build_match(fixture, lineups, events)
            came_on, bench_goals = read_bench(raw_events, team_of)
        except (ValueError, KeyError, TypeError, AttributeError):
            match = None  # events only add to a lineup, so carry on without
    has_events = match is not None
    if not has_events:
        # build_match checks that the events explain the score. Without events
        # it gets 0-0, and we never ask this match for its goals.
        match = tactics.build_match({**fixture, "goals": {"home": 0, "away": 0}}, lineups, [])
        came_on, bench_goals = {}, {}
    goals = dict(zip(names, (fixture["goals"]["home"], fixture["goals"]["away"])))
    return Game(match, competition, goals, places, came_on, bench_goals, has_events)


def fill_missing_ids(all_lineups):
    """Gives players without a number one of their own, so that their match can be used.

    New players from the youth team sometimes have none yet. The number is made
    up from the team and the name, and negative, so it can't be a real one.
    """
    for side in (side for lineups in all_lineups for side in lineups):
        for row in side_rows(side):
            if not row["id"] and row["name"]:
                row["id"] = -zlib.crc32(f"{side['team']['id']} {row['name']}".encode()) - 1


def side_rows(side):
    return [row["player"] for row in (side.get("startXI") or []) + (side.get("substitutes") or [])]


def same_person(first, second):
    """'M. Llorente' may be 'Marcos Llorente': one name is the other's short form."""
    a, b = injuries.words(first), injuries.words(second)
    return a == b or (len(a) > 1 and len(b) > 1 and a[-1] == b[-1] and a[0][0] == b[0][0]
                      and min(len(a[0]), len(b[0])) == 1)


def find_twins(all_lineups):
    """{number: the number to use instead} for players the source lists under two.

    Only within a team, only if the names agree, and never if both were in the
    same squad once: then they really are two people.
    """
    names, squads = defaultdict(dict), defaultdict(list)
    for side in (side for lineups in all_lineups for side in lineups):
        rows = side_rows(side)
        names[side["team"]["id"]].update((row["id"], row["name"]) for row in rows if row["id"] and row["name"])
        squads[side["team"]["id"]].append({row["id"] for row in rows})
    twins = {}
    for team, known in names.items():
        for player, name in known.items():
            others = [p for p in known if p != player and same_person(name, known[p])]
            # Three or more numbers for one name: too unclear to touch.
            if len(others) == 1 and not any({player, others[0]} <= squad for squad in squads[team]):
                twins[min(player, others[0])] = max(player, others[0])
    return twins


def load_source(name, competition, fixtures, read):
    """read(match id) gives (lineups, events), each None if not downloaded."""
    games, ids, answers = [], defaultdict(Counter), {}
    for fixture in fixtures:
        try:
            answers[fixture["fixture"]["id"]] = read(fixture["fixture"]["id"])
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            print(f"warning: unreadable {competition} match {fixture['fixture']['id']}: {type(error).__name__}",
                  file=sys.stderr)
    known = [lineups for lineups, _ in answers.values() if lineups]
    fill_missing_ids(known)
    twins = find_twins(known)
    people = [row for lineups in known for side in lineups for row in side_rows(side)]
    people += [event[role] for _, events in answers.values() for event in events or [] for role in ("player", "assist")]
    for person in people:
        person["id"] = twins.get(person["id"], person["id"])
    for fixture in fixtures:
        number = fixture["fixture"]["id"]
        try:
            lineups, events = answers.get(number, (None, None))
            if lineups is None:
                continue
            game = build_game(fixture, lineups, events, competition)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            print(f"warning: left out {competition} match {number}: {error or type(error).__name__}", file=sys.stderr)
            continue
        listed = {team: side["team"]["id"] for team, side in zip(game.goals, lineups)}
        for team, source_id in listed.items():
            ids[team][source_id] += 1
        games.append((game, listed))
    # A team with two ids means that a match listed its teams the wrong way round.
    usual = {team: count.most_common(1)[0][0] for team, count in ids.items()}
    kept = [game for game, listed in games if all(usual[team] == number for team, number in listed.items())]
    if len(kept) < len(games):
        print(f"warning: left out {len(games) - len(kept)} {competition} matches with unclear teams", file=sys.stderr)
    # previous_ids() wants ids, and here the name is the id.
    fixtures = [{**f, "teams": {side: {**team, "id": team["name"]} for side, team in f["teams"].items()}}
                for f in fixtures]
    return Source(name, competition, fixtures, kept)


def load_sources(cache):
    """{competition code: Source}."""
    sources = {code: load_source("Highlightly", league, highlightly.load_fixtures(cache, code),
                                 lambda number: highlightly.load_lineups(cache, number))
               for code, league in data.LEAGUES.items()}
    sources["CL"] = load_source("API-Football", CHAMPIONS_LEAGUE, collect_lineups.load_fixtures(cache),
                                lambda number: collect_lineups.load_lineups(cache, number))
    return sources


# ---------------------------------------------------------------- Choosing the eleven

def on_pitch(line, slot, sizes):
    """(depth, width) of a place, each 0 to 1, so that formations can be compared.

    sizes: players in each outfield line. The left of a back four and the left
    of a back five should be near each other, whatever their slot numbers.
    """
    count = sizes[line - 2]
    spacing = min(MAX_SPACING, 0.8 / max(count - 1, 1))
    return (line - 2) / max(len(sizes) - 1, 1), 0.5 + spacing * (slot - (count + 1) / 2)


def outfield_places(formation):
    sizes = [int(n) for n in formation.split("-")]
    return {(line, slot): on_pitch(line, slot, sizes)
            for line, count in enumerate(sizes, 2) for slot in range(1, count + 1)}


def credit_table(games, team, formation):
    """({player: {place: credit}}, {player: positions he has been listed in}).

    A start is worth its recency weight in the place it was made, and less the
    further away a place is. Being on the bench earns nothing.
    """
    slots = {(1, 1): None, **outfield_places(formation)}
    credit, listed = {}, defaultdict(set)
    for game, weight in zip(games, tactics.recency_weights(len(games))):
        line, places = game.match.lineups[team], game.places[team]
        drawn = outfield_places(line.formation) if places else {}
        for player in line.starters + line.bench:
            credit.setdefault(player.id, dict.fromkeys(slots, 0.0))
            listed[player.id].add(player.position)
        for player in line.starters:
            for slot, there in slots.items():
                here = drawn.get(places.get(player.id))
                if player.position == "G" or slot == (1, 1):
                    near = float(player.position == "G" and slot == (1, 1))
                elif here is None:
                    near = UNKNOWN_PLACE_CREDIT
                else:
                    near = max(0.0, 1 - abs(here[0] - there[0]) - abs(here[1] - there[1]))
                credit[player.id][slot] += weight * near
    return credit, listed


def pick_eleven(games, team, last_match_is_known, listed_out=frozenset(), back=frozenset(), available=frozenset()):
    """(formation, {place: player}, credit, players left out), or None without a formation.

    Choosing all eleven together matters: taking the best player for one place
    at a time can use up someone who is needed elsewhere.

    listed_out: players the injury lists rule out. back: regulars who can return.
    available: players to treat as fit and free, to see what changes without them.
    """
    matches = [game.match for game in games]
    formation = tactics.choose_formation(matches, team)
    if formation is None:
        return None
    credit, listed = credit_table(games, team, formation)
    banned = matches[-1].sent_off if last_match_is_known else frozenset()
    out = ((tactics.unavailable(matches, team, last_match_is_known) - back) | banned | listed_out) & set(credit) - available
    weights = tactics.recency_weights(len(games))
    for player in back - out:
        # The matches he missed say nothing about him, so only the others count.
        seen = sum(weight for game, weight in zip(games, weights) if player in squad(game, team))
        credit[player] = {slot: value * sum(weights) / seen for slot, value in credit[player].items()}

    def value(player, slot):
        score = credit[player][slot]
        # Far bigger than any credit: broken only if there is no other way to
        # name eleven. A stand-in goalkeeper is the last resort.
        if player in out:
            score -= 100
        # A midfielder who has never been listed as a defender does not play at the back.
        if slot[0] == 2 and "D" not in listed[player]:
            score -= 50
        if ("G" in listed[player]) != (slot == (1, 1)):
            score -= 10_000
        return score

    slots, players = [(1, 1), *outfield_places(formation)], sorted(credit)
    rows, columns = linear_sum_assignment(
        np.array([[value(player, slot) for player in players] for slot in slots]), maximize=True)
    return formation, {slots[r]: players[c] for r, c in zip(rows, columns)}, credit, out


def position_of(place, formation):
    """G, D, M or F. The first outfield line is the defence and the last the attack."""
    line = place[0]
    return "G" if line == 1 else "D" if line == 2 else "F" if line == formation.count("-") + 2 else "M"


def best_place(player, eleven, credit):
    return max(eleven, key=lambda slot: credit[player][slot])


def find_contests(formation, eleven, credit, out, returning, starts, names):
    """The closest calls, at most one per place: who nearly got it instead.

    returning: players we leave out only because they are just coming back. Each
    is a close call by definition, so they come first.
    """
    closest = {}
    for other in sorted(set(credit) - set(eleven.values()) - (out - returning)):
        place = best_place(other, eleven, credit)
        gap = (-1 - credit[other][place] if other in returning  # who started most comes first
               else credit[eleven[place]][place] - credit[other][place])
        if credit[other][place] > 0 and gap < min(CLOSE_CALL, closest.get(place, (CLOSE_CALL,))[0]):
            closest[place] = gap, other
    ranked = sorted((gap, place, other) for place, (gap, other) in closest.items())
    return [{"position": position_of(place, formation), "pick": names[eleven[place]],
             "pick_starts": starts[eleven[place]], "other": names[other], "other_starts": starts[other]}
            for _, place, other in ranked[:MAX_CONTESTS]]


# ---------------------------------------------------------------- Explaining it

def plural(count, word):
    return f"{count} {word}" if count == 1 else f"{count} {word}es" if word.endswith("ch") else f"{count} {word}s"


def weak(sample, word="match"):
    return f" Only {plural(sample, word)}, so weak evidence." if sample < WEAK_EVIDENCE else ""


def find_absent(games, team, out, listed, starts, names):
    """[(player id, reason)] for the regulars we left out, most starts first.

    listed: {player id: what the injury list says about him}.
    """
    last = games[-1]
    rows = []
    for player in sorted(out, key=lambda p: (-starts[p], names[p])):
        if player in last.match.sent_off:
            rows.append((player, f"sent off against {last.match.opponent(team)} on {injuries.spoken(last.day)}, "
                                 "which normally brings a ban"))
        elif starts[player] >= REGULAR_STARTS and player in listed:
            rows.append((player, listed[player]))
        elif starts[player] >= REGULAR_STARTS:
            seen = max(g.day for g in games if player in squad(g, team))
            rows.append((player, f"not in the squad for the last {tactics.SQUAD_WINDOW} matches we have "
                                 f"(last listed on {injuries.spoken(seen)}); the data does not say why"))
    return rows


def squad(game, team):
    line = game.match.lineups[team]
    return {p.id for p in line.starters + line.bench}


def cover_advice(games, team, eleven, absent, pick, starts, names):
    """Who comes in for the players we would otherwise have picked.

    pick(players) picks as if those players were free. All of them are asked
    about at once, because two absences can bring the same man in.
    """
    full = set(pick(frozenset(player for player, _ in absent))[1].values())
    missed = [player for player, _ in absent if player in full]
    cover = sorted(set(eleven.values()) - full, key=lambda p: (-starts[p], names[p]))
    if not missed or not cover:
        return []

    def spoken(players):
        *first, last = [names[player] for player in players]
        return f"{', '.join(first)} and {last}" if first else last

    return [{
        "title": f"Cover for {spoken(missed)}",
        "text": f"With {spoken(missed)} probably missing, {spoken(cover)} {'come' if len(cover) > 1 else 'comes'} into our eleven.",
        "evidence": "Starts in the last " + plural(len(games), "match") + ": "
                    + ", ".join(f"{names[p]} {starts[p]}" for p in missed + cover) + "." + weak(len(games)),
        "sample": len(games)}]


def bench_advice(games, team, eleven, out, names):
    """A substitute who keeps having a hand in goals and is not in our eleven."""
    goals, involved, appearances = Counter(), Counter(), Counter()
    for game in games:
        appearances.update(game.came_on.get(team, ()))
        goals.update(game.bench_goals.get(team, {}))
        involved.update(set(game.bench_goals.get(team, ())))
    known = sum(game.has_events for game in games)
    return [{
        "title": f"Give {names[player]} a longer look",
        "text": f"{names[player]} keeps having a hand in goals after coming on, yet our eleven, which follows "
                "the coach's own choices, leaves him out. He is the first change to consider.",
        "evidence": f"{goals[player]} goals and assists in {plural(appearances[player], 'appearance')} as a substitute, "
                    f"over the {plural(known, 'match')} with substitution data." + weak(appearances[player], "appearance"),
        "sample": appearances[player]}
        for player in sorted(goals, key=lambda p: (-goals[p], p))
        if involved[player] >= MIN_BENCH_GOALS and player in names and player not in out
        and player not in eleven.values()][:1]


def formation_advice(games, team, formation):
    """Two shapes, both used often enough to compare, with clearly different results."""
    points = defaultdict(list)
    for game in games:
        points[game.match.lineups[team].formation].append(game.points(team))
    tried = {shape: statistics.mean(p) for shape, p in points.items() if shape and len(p) >= MIN_FORMATION_MATCHES}
    if len(tried) < 2:
        return []
    best, worst = max(tried, key=tried.get), min(tried, key=tried.get)
    if tried[best] - tried[worst] < MIN_POINTS_GAP:
        return []
    sample = min(len(points[best]), len(points[worst]))
    return [{
        "title": f"{'Stay with' if best == formation else 'Think again about'} the {best}",
        "text": f"Results have been better in a {best} than in a {worst}. The opponents differed too, "
                "so the shape may not be the reason.",
        "evidence": f"{tried[best]:.1f} points a match in {plural(len(points[best]), 'match')} against {tried[worst]:.1f} "
                    f"in {len(points[worst])}." + weak(sample),
        "sample": sample}]


def stability_advice(games, team, changes):
    """A settled side that is winning, or heavy rotation that is not."""
    counts = [change for change in changes if change is not None]
    if len(counts) < MIN_CHANGE_COUNTS:
        return []
    average, points = statistics.mean(counts), statistics.mean(game.points(team) for game in games)
    if average <= SETTLED and points >= 1.5:
        title, text = "Keep the side together", ("The coach has hardly changed the eleven and results have held up, "
                                                 "so there is little reason to start now.")
    elif average >= ROTATING and points <= 1:
        title, text = "Settle on an eleven", ("The eleven has changed a lot from match to match and results have been poor. "
                                              "Injuries may be the cause of both.")
    else:
        return []
    return [{"title": title, "text": text,
             "evidence": f"{average:.1f} changes on average between {games[0].competition} matches in a row, and "
                         f"{points:.1f} points a match over {plural(len(games), 'match')}." + weak(len(games)),
             "sample": len(games)}]


def days_between(first, second):
    return (date.fromisoformat(second) - date.fromisoformat(first)).days


def rate_confidence(games, share, day, latest_is_missing, absences):
    """("good", "fair" or "low", why). share: how often the eleven started, 0 to 1."""
    last = games[-1]
    gap = days_between(last.day, day)
    reason = (f"Based on {plural(len(games), f'{last.competition} match')}, the latest on {last.day}. "
              f"The players in this eleven started {share:.0%} of them on average.")
    if gap > GOOD_DAYS:
        reason += f" That latest match is {gap} days before this one, so injuries, form and transfers may have changed."
    if latest_is_missing:
        reason += " The team's most recent match is not downloaded yet."
    if absences > MAX_ABSENCES:
        reason += f" We expect {absences} regulars to be missing, which makes the eleven harder to guess."
    if not last.has_events:
        reason += " Red cards in the latest match are not known yet."
    if len(games) < LOW_MATCHES:
        return "low", reason
    good = (len(games) >= GOOD_MATCHES and share >= GOOD_SHARE and gap <= GOOD_DAYS and absences <= MAX_ABSENCES
            and not latest_is_missing and last.has_events)
    return ("good" if good else "fair"), reason


def judge_news(items, games, team):
    """(players to leave out, regulars who can return, others who are just coming back)."""
    squads = squads_of(games, team)
    out, back, returning = set(), set(), set()
    for item in items:
        if item.player in (None, injuries.UNSURE):
            continue  # shown, but it does not touch the eleven
        regular = injuries.is_clear_regular(item.player, squads)
        started = any(item.player in s.starters for s in squads)
        if item.old and item.status == "out":
            # He has had time to recover, so the list no longer keeps him out. If
            # his missed squads do, he is at least a close call.
            if started:
                returning.add(item.player)
            continue
        if item.status == "out" or not regular:
            out.add(item.player)
            if item.status != "out" and started:
                returning.add(item.player)
        elif item.status == "back":
            back.add(item.player)
    return frozenset(out), frozenset(back), frozenset(returning)


def prefer_fit(old_news, pick, starts):
    """The players with old injury news who should make way for a fit one.

    We don't know if they have recovered, so each needs clearly more starts than
    whoever would come in for him. Fewest starts are judged first, because the
    choice for one can change who is left to replace the next.
    """
    rested = frozenset()
    for player in sorted(old_news & set(starts), key=lambda p: (starts[p], p)):
        eleven = set(pick(without=rested)[1].values())
        if player not in eleven:
            continue
        comes_in = set(pick(without=rested | {player})[1].values()) - eleven
        if all(starts[player] - starts[fit] < CLEARLY_MORE_STARTS for fit in comes_in):
            rested |= {player}
    return rested


def squads_of(games, team):
    return [injuries.Squad(g.day, frozenset(p.id for p in g.match.lineups[team].starters),
                           frozenset(p.id for p in g.match.lineups[team].bench)) for g in games]


def write_news(items, games, team, day, picked, pick_without, starts, names):
    """The "news" entries, most important player first."""
    _, eleven, credit, _ = picked
    squads, entries = squads_of(games, team), []
    chosen = set(eleven.values())
    for item in items:
        player = item.player
        known = player not in (None, injuries.UNSURE)
        started = starts[player] if known else 0
        if injuries.mentions(item.reason, injuries.NOT_FITNESS) and started < REGULAR_STARTS:
            continue  # such as the loan or ban of someone who hardly plays here
        if item.status == "back" and not started:
            continue  # nobody is waiting for a player who has not started
        rival = None
        if known and player in chosen and item.status == "back":
            rival = " and ".join(names[p] for p in sorted(set(pick_without(player)[1].values()) - chosen)) or None
        elif known and started:
            rival = names[eleven[best_place(player, eleven, credit)]]
        name = names[player] if known else item.name
        entries.append({
            "name": name, "status": item.status, "reason": item.reason or "no reason published", "as_of": item.as_of,
            "starts": None if player is injuries.UNSURE else started, "of": len(games),
            "text": injuries.tell(item, name, known and injuries.is_clear_regular(player, squads), day,
                                  len(games), started, known and player in chosen, rival)})
    order = {"out": 0, "doubt": 1, "back": 2}
    return sorted(entries, key=lambda e: (-(e["starts"] or 0), order[e["status"]], e["name"]))[:MAX_NEWS]


def suggest(source, team, side, day, ban_applies, team_list=(), competition="E0", today=None):
    """One team's entry in lineups.json, or a sentence saying why there is none.

    today: the day we build, so that we don't write about coming matches as if
    they had been played. Left out, it is the day of the match.

    team_list: the team's injury lists, see injuries.team_lists().
    ban_applies: this is the team's next match in the competition its lineups
    come from, so a red card in its last one normally rules a player out.
    """
    games = [g for g in source.games if g.day < day and team in g.goals][-RECENT_MATCHES:]
    if not games:
        return "no lineups downloaded yet"
    played = [f["fixture"] for f in source.fixtures
              if f["fixture"]["date"][:10] < day and team in collect_lineups.names_in(f)]
    latest_is_missing = played[-1]["id"] != games[-1].match.id
    last_match_is_known = ban_applies and not latest_is_missing
    matches = [game.match for game in games]
    names = {player: name for player, name in tactics.names_of(matches).items()
             if any(player in squad(game, team) for game in games)}
    lists = injuries.lists_before(team_list, day)
    items = injuries.read_news(lists, squads_of(games, team), names, source.name == "API-Football", day, competition,
                               today or day)
    listed_out, back, returning = judge_news(items, games, team)

    def pick(available=frozenset(), without=frozenset()):
        return pick_eleven(games, team, last_match_is_known, listed_out | without, back - without, available)

    picked = pick()
    if picked is None:
        return "no formation listed in its lineups"
    starts = Counter(player for match in matches for player in tactics.starter_ids(match, team))
    old_news = {item.player for item in items if item.old and item.status == "out"}
    rested = prefer_fit(old_news, pick, starts)
    picked = pick(without=rested)
    formation, eleven, credit, out = picked
    # Picking someone in spite of old injury news makes him a doubt, not "out".
    items = [replace(item, status="doubt") if item.status == "out" and item.old and item.player in eleven.values()
             else item for item in items]
    if days_between(games[-1].day, day) > injuries.OLD_DAYS:
        # Whoever missed the last two squads has had time to return: close calls.
        started = set().union(*(tactics.starter_ids(match, team) for match in matches))
        returning |= (out - listed_out - matches[-1].sent_off) & started

    previous = tactics.previous_ids(source.fixtures)
    before = {g.match.id: g.match for g in source.games}
    changes = []
    for match in matches:
        earlier = before.get(previous.get((team, match.id)))
        changes.append(None if earlier is None else
                       11 - len(tactics.starter_ids(match, team) & tactics.starter_ids(earlier, team)))
    listed = {item.player: f"{item.reason.lower() or 'no reason published'}, listed as "
                           f"{'out' if item.status == 'out' else 'a doubt'} for the match on {injuries.spoken(item.as_of)}"
              for item in items if item.status != "back"}
    # Players on their way back, or left out on a near tie, are close calls, not absentees.
    coming_back = {item.player for item in items if item.status == "back"}
    absent = find_absent(games, team, out - coming_back - rested, listed, starts, names)
    doubts = {item.player for item in items if item.status == "doubt"}
    advice = (cover_advice(games, team, eleven, absent, pick, starts, names)
              + bench_advice(games, team, eleven, out, names)
              + formation_advice(games, team, formation) + stability_advice(games, team, changes))
    share = statistics.mean(starts[player] for player in eleven.values()) / len(games)
    confidence, why = rate_confidence(games, share, day, latest_is_missing, len(absent))
    return {
        "name": team, "side": side, "formation": formation,
        "players": [{"name": names[player], "position": position_of(place, formation), "line": place[0],
                     "slot": place[1], "starts": starts[player], "of": len(games),
                     **({"doubt": True} if player in doubts else {})}
                    for place, player in sorted(eleven.items())],
        "matches": [{"date": g.day, "opponent": g.match.opponent(team), "competition": g.competition,
                     "formation": g.match.lineups[team].formation, "changes": change}
                    for g, change in reversed(list(zip(games, changes)))],
        "contests": find_contests(formation, eleven, credit, out, returning, starts, names),
        "absent": [{"name": names[player], "reason": reason} for player, reason in absent],
        "advice": advice[:MAX_ADVICE],
        "news": write_news(items, games, team, day, picked, lambda player: pick(without=rested | {player}), starts, names),
        # An early list alone says too little to be called "the" news.
        "news_as_of": max((entry["day"] for entry in lists if entry["complete"]), default=None),
        "confidence": confidence, "confidence_reason": why, "source": source.name,
    }


# ---------------------------------------------------------------- All fixtures

def build(predictions, sources, team_lists=None):
    """team_lists: {team: its injury lists}, see injuries.team_lists()."""
    team_lists = team_lists or {}
    lineups, left_out, today = [], [], predictions["generated_at"][:10]
    # A league team keeps its Highlightly lineups in the Champions League.
    home_source = {team: "CL" for team in sources["CL"].teams()}
    home_source |= {side: league["code"] for league in predictions["leagues"] if league["code"] in data.LEAGUES
                    for fixture in league["fixtures"] for side in (fixture["home"], fixture["away"])}
    home_source |= {team: code for code in data.LEAGUES for team in sources[code].teams()}
    for league in predictions["leagues"]:
        code, seen, found = league["code"], set(), 0
        for fixture in league["fixtures"]:
            number, teams = match_id(code, fixture), []
            for side in ("home", "away"):
                team = fixture[side]
                source = sources[home_source.get(team, code)]
                if source.fixtures and team not in source.teams():  # a naming gap, not just missing data
                    print(f"warning: {source.name} has no {source.competition} team called {team!r}; "
                          f"known: {sorted(source.teams())}", file=sys.stderr)
                ban_applies = source is sources[code] and team not in seen
                entry = suggest(source, team, side, fixture["date"], ban_applies, team_lists.get(team, ()), code,
                                today)
                if isinstance(entry, str):
                    left_out.append({"id": number, "team": team, "reason": entry})
                    entry = None
                teams.append(entry)
                seen.add(team)
            if any(teams):
                lineups.append({"id": number, "league": code, "teams": teams})
                found += sum(team is not None for team in teams)
        print(f"{league['name']}: {found} of {2 * len(league['fixtures'])} lineups")
    return {"generated_at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}", "lineups": lineups, "left_out": left_out}


# ---------------------------------------------------------------- How good is it?

def check(source, min_history=LOW_MATCHES):
    """Replays the past: guess each lineup from that team's earlier matches only.

    Compared with the simplest rival, the same eleven as last time. A match is
    skipped if the team's match before it is not downloaded, which would handicap both.
    """
    previous, earlier, rows = tactics.previous_ids(source.fixtures), defaultdict(list), []
    for game in source.games:
        for team in game.goals:
            past = [g for g in earlier[team] if g.match.season == game.match.season][-RECENT_MATCHES:]
            if len(past) >= min_history and previous.get((team, game.match.id)) == past[-1].match.id:
                real, picked = game.match.lineups[team], pick_eleven(past, team, True)
                if picked:
                    ids = tactics.starter_ids(game.match, team)
                    rows.append((len(ids & set(picked[1].values())),
                                 len(ids & tactics.starter_ids(past[-1].match, team)), picked[0] == real.formation))
            earlier[team].append(game)
    if not rows:
        return None
    ours, same, shape = zip(*rows)
    return {"lineups": len(rows), "right_of_11": round(statistics.mean(ours), 2),
            "same_as_last_right": round(statistics.mean(same), 2), "formation_right": round(statistics.mean(shape), 2)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--predictions", type=Path, default=PREDICTIONS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--check", action="store_true", help="test on past matches instead of writing the file")
    args = parser.parse_args(argv)
    sources = load_sources(args.cache)
    if args.check:
        for source in sources.values():
            print(f"{source.competition}:", {n: check(source, n) for n in (1, LOW_MATCHES, GOOD_MATCHES)})
        return 0
    team_lists = injuries.team_lists(collect_lineups.load_schedule(args.cache), injuries.load_lists(args.cache))
    try:
        result = build(json.loads(args.predictions.read_text(encoding="utf-8")), sources, team_lists)
        write_atomically(args.out, json.dumps(result, ensure_ascii=False, allow_nan=False) + "\n")
    except (OSError, ValueError, KeyError) as error:
        print(f"error: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
