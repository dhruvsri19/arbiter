"""Writes a plan for each upcoming match: what went wrong, and what to do about this opponent.

    python3 -m footy.gameplan [--predictions FILE] [--out FILE]

footy/ratings.py turns the results files into numbers, footy/postmortem.py
explains the matches already played, and this file sets the two teams against
each other. Run footy.build first (it writes predictions.json). At the end it also
has footy/history.py describe every past match. How every number and rule works
is in docs/gameplan.md.
"""
import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from math import ceil, floor
from pathlib import Path

import pandas as pd

from footy.approach import WAITING, make_sides, make_tactics
from footy.assets import ranks_by_day
from footy.build import CURRENT_SEASON, describe, write_atomically
from footy.build import DEFAULT_OUT as PREDICTIONS
from footy.build_on import own_points
from footy.europe import CL, MAIN_LEAGUES
from footy.gameplan_words import BEST, CAREFUL, DIFFERENT_LEAGUES, LINKS, MEETINGS, OURS, PROBLEM, RULES, SMALL_SAMPLE, THEIRS, UNITS, WEAK_DEFENCE
from footy.headline import write_headline
from footy.history import write_history
from footy.postmortem import (A_LITTLE, A_LOT, RECENT, beaten_by, day, last_matches, league_averages, possessive, problems)
from footy.preview import match_id
from footy.ratings import (LEAGUE_NAMES, MEASURES, MIN_MATCHES, by_team, can_drive, level, load_champions_league, load_rows,
                           name_league_once, quality, rate_league, show, standing)
from footy.side import situation
from footy.teaser import write_teaser

DEFAULT_OUT = PREDICTIONS.with_name("gameplans.json")
LINEUPS = PREDICTIONS.with_name("lineups.json")
MAX_POINTS = 3
MIN_POINTS = 2
SMALL_POINTS = 2   # where all ranks rest on a few Champions League matches
MAX_PROBLEMS = 2   # points about our own troubles, for a side that has enough of them already
CLOSE = 0.15   # duel: the ranks are even if they differ by less than this share of the league


class NoSource(Exception):
    """There is nothing to write, so the old file is better."""


# ---------------------------------------------------------------- The plan

def number(value, name):
    return f"{value:.1f}" if name == "xg" else f"{value:.0f}"


def real_example(name, us, them, attacking):
    """A sentence about a match that shows the opponent doing this, or about the last meeting."""
    if name == "second half":
        side, theirs = ("against", "second_half_against") if attacking else ("for", "second_half_for")
        recent = [row for row in them["rows"][-RECENT:] if row[f"half_{side}"] is not None]
        times = sum(row[f"goals_{side}"] > row[f"half_{side}"] for row in recent)
        often, high = times * 2 > len(recent), them["ratings"][theirs]["value"] > them["ratings"][theirs]["average"]
        if often != high:  # a few big scores made the average, so the count would only confuse
            return ""
        return (f"{them['name']} have {'conceded' if attacking else 'scored'} after the break in {times} of their last "
                f"{len(recent)} {them['history']} matches.")
    unit = UNITS[name]
    met = [row for row in us["rows"] if row["opponent"] == them["name"]
           and None not in (row[f"{name}_for"], row[f"{name}_against"])]
    if met:
        ours, theirs = (number(met[-1][f"{name}_{side}"], name) for side in ("for", "against"))
        return f"When they met on {day(met[-1]['date'])}, {us['name']} had {ours} {unit} to {possessive(them['name'])} {theirs}."
    field = f"{name}_{'against' if attacking else 'for'}"
    recent = [row for row in them["rows"][-RECENT:] if row[field] is not None]
    if not recent:
        return ""
    row = max(recent, key=lambda row: row[field])
    amount, date = f"{number(row[field], name)} {unit}", day(row["date"])
    good = level(them["ratings"][MEETINGS[name].defence if attacking else MEETINGS[name].attack]) == "strong"
    if attacking:
        return (f"The most {them['name']} have allowed lately is {amount}, to {row['opponent']} on {date}." if good else
                f"{row['opponent']} managed {amount} against {them['name']} on {date}.")
    place = "at home to" if row["venue"] == "H" else "away to"
    return (f"{them['name']} had {amount} {place} {row['opponent']} on {date}." if good else
            f"{possessive(them['name'])} best lately was {amount}, {place} {row['opponent']} on {date}.")


def how_often(name, us, attacking):
    """How often our own problem has shown lately, or nothing if it has not."""
    average = us["averages"].get(name)
    if not average:
        return ""
    if attacking:
        limit = round(average * A_LITTLE, 1) if name == "xg" else floor(average * A_LITTLE)
    else:
        limit = round(average * A_LOT, 1) if name == "xg" else ceil(average * A_LOT)
    recent = [row[f"{name}_{'for' if attacking else 'against'}"] for row in us["rows"][-RECENT:]]
    recent = [value for value in recent if value is not None]
    times = sum(value <= limit if attacking else value >= limit for value in recent)
    if times < 3:
        return ""
    fewer = "less" if name == "xg" else "fewer"
    return (f"{us['name']} have {'managed' if attacking else 'allowed'} {number(limit, name)} {UNITS[name]} or "
            f"{fewer if attacking else 'more'} in {times} of their last {len(recent)} {us['history']} matches.")


def link_sentences(us, them, slot):
    """What went wrong lately, for either side, that belongs to this kind of point."""
    family, attacking = slot
    for team, wanted, version in ((us, (family, attacking), 1), (them, (family, not attacking), 2)):
        for problem in team["problems"]:
            link = LINKS.get(problem["title"])
            if link and link[0] == wanted and link[version]:
                yield link[version].format(name=team["name"], count=problem["count"], of=f"{problem['of']} {team['history']}", times=problem["of"])


def make_point(us, them, name, attacking, basis, title, wording, score):
    meeting = MEETINGS[name]
    our_key, their_key = (meeting.attack, meeting.defence) if attacking else (meeting.defence, meeting.attack)
    ours, theirs = us["ratings"][our_key], them["ratings"][their_key]
    mixed = us["competition"] != them["competition"]
    text = wording.format(
        us=us["name"], them=them["name"], possessive_us=possessive(us["name"]), possessive_them=possessive(them["name"]),
        our_rank=standing(ours, us["competition"]), their_rank=standing(theirs, them["competition"]),
        made=meeting.made, allowed=meeting.allowed)
    slot = (meeting.family, attacking)
    # One sentence from real matches: a recurring problem if there is one, else our own trouble, else theirs.
    extra = next(link_sentences(us, them, slot), "")
    if not extra and basis == PROBLEM and name in UNITS and name != "goals":
        extra = how_often(name, us, attacking)
    if basis != OURS:  # a strength needs no example of the opponent on a good or a bad day
        extra = extra or real_example(name, us, them, attacking)
    our_phrase, their_phrase = (meeting.makes, meeting.allows) if attacking else (meeting.allows, meeting.makes)
    text = name_league_once(text, us["competition"], them["competition"])
    return {"title": title if isinstance(title, str) else title[name], "text": f"{text} {extra}".strip(),
            "evidence": f"{show(us, our_phrase, ours, mixed)}; {show(them, their_phrase, theirs, mixed)}",
            "plain": text, "basis": basis, "sample": min(us["rated"], them["rated"]), "measures": [our_key, their_key],
            "score": score, "slot": slot}


def agrees(team, end, rating):
    """Does this rank fit the one classification that all text about the team uses (approach.Side)?"""
    return level(rating) == team["outlook"][end]


def share_chances(us, them):
    """True if both teams have xG or both have shots. If not, goals are all we can compare."""
    return any({f"{name}_for", f"{name}_against"} <= set(us["ratings"]) & set(them["ratings"]) for name in ("xg", "shots", "target"))


def candidates(us, them, attacking, strict=True):
    """(score, name, our rating, their rating) for each kind of number both teams have.

    The score is higher when the ranks are far from average, and when the
    measure has gone with later results. A rank for chances is used only if it
    agrees with the team's overall classification, so that the plan and the
    tactics can't tell two stories. strict=False lifts that for a plain mention.
    """
    our_side, their_side = ("attack", "defence") if attacking else ("defence", "attack")
    for name, meeting in MEETINGS.items():
        if name == "goals" and share_chances(us, them):
            continue
        our_key, their_key = getattr(meeting, our_side), getattr(meeting, their_side)
        if our_key in us["ratings"] and their_key in them["ratings"] and can_drive(our_key) and can_drive(their_key):
            ours, theirs = us["ratings"][our_key], them["ratings"][their_key]
            if strict and meeting.family == "chances" and not (agrees(us, our_side, ours) and agrees(them, their_side, theirs)):
                continue
            score = (abs(quality(ours) - 0.5) * MEASURES[our_key].matters
                     + abs(quality(theirs) - 0.5) * MEASURES[their_key].matters)
            yield score, name, ours, theirs


def make_plan(us, them):
    """Two or three points for one team against this opponent, strongest first.

    One of them is always about what works for the team itself (see build_on.py). For
    a side that isn't the favourite it comes first, and at most MAX_PROBLEMS points
    are about its troubles.
    """
    side, other = us["side"], them["side"]
    most = SMALL_POINTS if us["competition"] == LEAGUE_NAMES[CL] else MAX_POINTS
    best = {}
    for attacking in (True, False):
        for score, name, ours, theirs in candidates(us, them, attacking):
            slot = (MEETINGS[name].family, attacking)
            rule = RULES[slot].get((level(ours), level(theirs)))
            if rule and (slot not in best or score > best[slot]["score"]):
                basis, title, wordings = rule
                if us["outlook"]["careful"]:
                    title, wordings = CAREFUL.get(title if isinstance(title, str) else "", (title, wordings))
                best[slot] = make_point(us, them, name, attacking, basis, title, side.choose(wordings, other, "plan"), score)
    slot = ("chances", True)
    if slot not in best and them["outlook"]["defence"] == "weak":
        # Our own attack is hard to place here, but their weak defence is worth telling anyway.
        weak = [choice for choice in candidates(us, them, True, strict=False)
                if MEETINGS[choice[1]].family == "chances" and level(choice[3]) == "weak"]
        if weak:
            score, name, *_ = max(weak, key=lambda choice: choice[0])
            best[slot] = make_point(us, them, name, True, THEIRS, "Their defence is the way in",
                                    side.choose(WEAK_DEFENCE, other, "weak defence"), score)
    points = sorted(best.values(), key=lambda point: -point["score"])
    own = own_points(side, other, points)
    if len(own) >= most and not any(len(point["measures"]) == 2 for point in own):
        own = own[:most - 1]  # one point must meet the opponent's numbers
    points = [point for point in points if point["slot"] not in {taken["slot"] for taken in own}]
    if situation(side, other) == "favourite" and not side.best:
        points = points[:most - len(own)] + own
        points = sorted(points, key=lambda point: -point["score"])
    else:
        problems = [point for point in points if point["basis"] == PROBLEM][:MAX_PROBLEMS]
        rest = [point for point in points if (point["basis"] != PROBLEM or point in problems)]
        points = own + rest[:most - len(own)]
        if len(own) > 1:  # the results already tell of real matches
            points = own + [{**point, "text": point["plain"]} for point in points[len(own):]]
    return points + fallback_points(us, them, points)


def fallback_points(us, them, points):
    """Fill up to two points when neither side stands out, without pretending that one does."""
    extra, taken = [], {point["slot"] for point in points}
    ways = [  # (are we attacking?, which numbers will do, how to choose, basis, title, wording)
        (True, lambda ours, theirs: level(theirs) == "weak", lambda ours, theirs: -quality(theirs), THEIRS, "Go for the weak spot",
         "{them} are {their_rank} for {allowed}, which gives {us} something clear to work on."),
        (True, lambda ours, theirs: level(theirs) == "middling", lambda ours, theirs: -quality(theirs), THEIRS, "Look for small gains",
         "A smaller opening, but still one to try: {them} are {their_rank} for {allowed}."),
        (False, lambda ours, theirs: True, lambda ours, theirs: quality(theirs), PROBLEM, "Keep an eye on their attack",
         "One number to watch in {possessive_them} attack is {made}, where they are {their_rank}."),
        (True, lambda ours, theirs: True, lambda ours, theirs: quality(ours), OURS, "Lean on what works",
         "Going forward, the number to lean on is {made}: {us} are {our_rank}, and {them} are {their_rank} for {allowed}."),
    ]
    for attacking, suits, order, basis, title, wording in ways:
        for strict in (True, False):  # first the numbers that agree with everything else we say about these teams
            choices = [choice for choice in candidates(us, them, attacking, strict)
                       if (MEETINGS[choice[1]].family, attacking) not in taken and suits(*choice[2:])]
            if choices and len(points) + len(extra) < MIN_POINTS:
                score, name, *_ = max(choices, key=lambda choice: order(*choice[2:]))
                extra.append(make_point(us, them, name, attacking, basis, title, wording, score))
                taken.add(extra[-1]["slot"])
                break
    return extra


def make_duels(home, away):
    """Rank against rank: who has the better of each meeting on paper."""
    pairs = []
    names = (("xg", "chances"), ("target", "shots on target"), ("corners", "corners"))
    if not share_chances(home, away):
        names = (("goals", "goals"), ("second half", "goals after half-time"))
    for name, label in names:
        for side, att, dfn in (("home", home, away), ("away", away, home)):
            keys = MEETINGS[name].attack, MEETINGS[name].defence
            pairs.append((f"{side}_{name}".replace(" ", "_"), f"{att['name']} {label} v {dfn['name']} defence",
                          *(keys if side == "home" else reversed(keys))))
    pairs.append(("shot_share", "Share of all shots", "shot_share", "shot_share"))
    duels = []
    for key, label, home_key, away_key in pairs:
        if home_key not in home["ratings"] or away_key not in away["ratings"]:
            continue
        sides = home["ratings"][home_key], away["ratings"][away_key]
        gap = quality(sides[0]) - quality(sides[1])
        lead = sides[1]["rank"] - sides[0]["rank"]  # leagues differ in size, so check the plain ranks agree
        duels.append({"key": key, "label": label,
                      **{side: {field: rating[field] for field in ("value", "rank", "of")}
                         for side, rating in zip(("home", "away"), sides)},
                      "edge": "even" if abs(gap) < CLOSE or gap * lead <= 0 else "home" if gap > 0 else "away"})
    return duels


# ---------------------------------------------------------------- Putting it together

def describe_team(team, side, opponent, plan, tactics):
    rows = team["rows"]
    return {
        "name": team["name"], "side": side, "competition": team["competition"],
        "matches_used": team["rated"], "data_through": f"{rows[-1]['date']:%Y-%m-%d}",
        "last_matches_label": f"Last {min(RECENT, len(rows))} {team['history']} matches",
        "last_matches": last_matches(rows, team["averages"]),
        "problems": team["problems"],
        "beaten_by": beaten_by(rows, team["spreads"], opponent["name"], opponent["ratings"]),
        "plan": [{key: value for key, value in point.items() if key not in ("score", "slot", "plain")}
                 for point in plan],
        "tactics": tactics,
    }


def make_gameplan(code, fixture, home, away, used, lineups=None):
    """The whole plan for one match, or a reason why there is none. used: see teaser.py.

    lineups: {"home": the team's entry in lineups.json, or only a formation such as "4-3-3", "away": ...}, if known.
    """
    for team in (home, away):
        if team["rated"] < MIN_MATCHES:
            return None, f"{team['name']} have played only {team['rated']} {team['competition']} matches this season"
        if not {"goals_for", "goals_against"} <= set(team["ratings"]):
            return None, "too few teams in the results files to compare with"
        team["problems"] = problems(team["rows"], team["league_rows"], team["averages"])
    sides = make_sides(home, away, fixture, lineups, used)
    for team, side in ((home, sides["home"]), (away, sides["away"])):
        team["side"] = side
        team["outlook"] = {"attack": side.attack, "defence": side.defence, "careful": side.approach in WAITING}
    plans = make_plan(home, away), make_plan(away, home)
    for side, plan in zip(sides.values(), plans):
        side.leads = [point["measures"][0] for point in plan if point["basis"] in (OURS, BEST)]
    cards = make_tactics(sides, fixture)
    teams = [describe_team(home, "home", away, plans[0], cards["home"]), describe_team(away, "away", home, plans[1], cards["away"])]
    if min(len(team["plan"]) for team in teams) < MIN_POINTS:
        return None, "too few statistics in the results files"
    notes = []
    if home["competition"] != away["competition"]:
        notes = DIFFERENT_LEAGUES
    elif home["competition"] == LEAGUE_NAMES[CL]:
        notes = [note.format(count=min(home["rated"], away["rated"])) for note in SMALL_SAMPLE]
    for team, side, other in zip(teams, (sides["home"], sides["away"]), (sides["away"], sides["home"])):
        if notes:
            team["plan"][0]["text"] += f" {side.choose(notes, other, 'note')}"
            team["tactics"]["approach"]["evidence"] += f". {notes[0]}"
    headline, question = write_headline(sides["home"], sides["away"], used)
    return {"id": match_id(code, fixture), "league": code, "date": fixture["date"], "home": home["name"], "away": away["name"],
            "headline": headline, "question": question, "teaser": write_teaser(sides["home"], sides["away"], used),
            "duels": make_duels(home, away), "teams": teams}, None


class Sources:
    """This season's results, each source read once, cut off at the date of a match."""

    def __init__(self):
        self.files, self.failed, self.cut = {}, {}, {}

    def read(self, code):
        if code not in self.files:
            try:
                self.files[code] = load_champions_league() if code == CL else load_rows(code, CURRENT_SEASON)
            except Exception as error:  # networks and parsers fail in many ways
                print(f"warning: no statistics for {LEAGUE_NAMES[code]}: {describe(error)}", file=sys.stderr)
                self.files[code], self.failed[code] = [], describe(error)
        return self.files[code]

    def before(self, code, date):
        """The competition as it stood before a day: nothing later is ever used."""
        if (code, date) not in self.cut:
            rows = [row for row in self.read(code) if row["date"] < pd.Timestamp(date)]
            averages, spreads = league_averages(rows)
            self.cut[code, date] = rows, by_team(rows), rate_league(rows), averages, spreads, ranks_by_day(rows)
        return self.cut[code, date]

    def team_in(self, name, competition, date):
        """A team as one competition's results show it, or None if it isn't in them."""
        rows, teams, ratings, averages, spreads, ranks = self.before(competition, date)
        if name not in teams:
            return None
        # competition: where the ratings come from. history: where the matches come from.
        return {"name": name, "competition": LEAGUE_NAMES[competition], "history": LEAGUE_NAMES[competition],
                "rows": teams[name], "rated": len(teams[name]), "ratings": ratings[name],
                "league_rows": rows, "averages": averages, "spreads": spreads, "ranks_by_day": ranks}

    def find_teams(self, names, code, date):
        """(two teams, None), or (None, why not)."""
        codes = MAIN_LEAGUES if code == CL else [code]
        found = [next((team for league in codes if (team := self.team_in(name, league, date))), None) for name in names]
        if code == CL and None in found:
            found = [self.in_europe(name, team, date) for name, team in zip(names, found)]
        missing = [name for name, team in zip(names, found) if not team]
        if not missing:
            return (self.on_equal_terms(found) if code == CL else found), None
        failed = [LEAGUE_NAMES[league] for league in (*codes, CL) if league in self.failed]
        return None, (f"no league statistics for {' or '.join(missing)}"
                      + (f"; could not read {', '.join(failed)}" if failed else ""))

    def on_equal_terms(self, teams):
        """Both teams rated on the same measures: some leagues have goals only, others also shots and xG.

        A shot count with nothing to set against it can't become advice about this opponent.
        """
        shared = set(teams[0]["ratings"]) & set(teams[1]["ratings"])
        return [{**team, "ratings": {key: rating for key, rating in team["ratings"].items() if key in shared}} for team in teams]

    def in_europe(self, name, domestic, date):
        """Rate a team on this season's Champions League matches, as its opponent has no league statistics.

        A team that does have them keeps its own league matches for the
        post-mortem: those say much more about what went wrong.
        """
        europe = self.team_in(name, CL, date)
        if not europe or not domestic:
            return europe
        return {**domestic, **{key: europe[key] for key in ("competition", "rated", "ratings")}}


def read_lineups(path):
    """{match id: {"home": team, "away": team}} from lineups.json, or {}: the plans work without it."""
    try:
        lineups = json.loads(path.read_text(encoding="utf-8"))["lineups"]
        return {entry["id"]: {team["side"]: team for team in entry["teams"]} for entry in lineups}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"warning: no lineups: {describe(error)}", file=sys.stderr)
        return {}


def build(predictions, lineups=None, sources=None):
    sources, plans, left_out = sources or Sources(), [], []
    used, crashed = Counter(), 0
    for league in predictions["leagues"]:
        made = 0
        for fixture in league["fixtures"]:
            teams, reason = sources.find_teams((fixture["home"], fixture["away"]), league["code"], fixture["date"])
            plan = None
            if teams:
                try:
                    plan, reason = make_gameplan(league["code"], fixture, *teams, used,
                                                  (lineups or {}).get(match_id(league["code"], fixture)))
                except Exception as error:  # one odd match must not cost the reader all the others
                    reason, crashed = f"the plan could not be worked out ({describe(error)})", crashed + 1
                    print(f"warning: {fixture['home']} v {fixture['away']}: {reason}", file=sys.stderr)
            if plan:
                plans.append(plan)
                made += 1
            else:
                left_out.append({"id": match_id(league["code"], fixture), "reason": reason})
        print(f"{league['name']}: {made} of {len(league['fixtures'])} fixtures have a game plan")
    if sources.files and len(sources.failed) == len(sources.files):
        raise NoSource("no results file could be read")
    if crashed and not plans:
        raise NoSource("no plan could be worked out")
    return {"generated_at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}", "plans": plans, "left_out": left_out}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--predictions", type=Path, default=PREDICTIONS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--lineups", type=Path, default=LINEUPS, help="for the predicted elevens; may be missing")
    args = parser.parse_args(argv)
    try:
        sources = Sources()
        result = build(json.loads(args.predictions.read_text(encoding="utf-8")), read_lineups(args.lineups), sources)
        write_atomically(args.out, json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")
        write_history(args.out.with_name("schedule.json"), args.out.with_name("history.json"), sources.read)
    except (NoSource, OSError, ValueError, KeyError) as error:
        print(f"error: {describe(error)}", file=sys.stderr)
        return 1
    print(f"Wrote {args.out}: {len(result['plans'])} game plans, {len(result['left_out'])} fixtures left out")
    return 0


if __name__ == "__main__":
    sys.exit(main())
