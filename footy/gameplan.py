"""Writes a plan for each upcoming match: what went wrong, and what to do about this opponent.

    python3 -m footy.gameplan [--predictions FILE] [--out FILE]

footy/ratings.py turns the results files into numbers, footy/postmortem.py
explains the matches already played, and this file sets the two teams against
each other. Run footy.build first (it writes predictions.json). How every number
and rule works is in docs/gameplan.md.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from math import ceil, floor
from pathlib import Path
from zlib import crc32

import pandas as pd

from footy.build import CURRENT_SEASON, describe, write_atomically
from footy.build import DEFAULT_OUT as PREDICTIONS
from footy.europe import CL, MAIN_LEAGUES
from footy.gameplan_words import HEADLINES, LINKS, MEETINGS, OURS, PROBLEM, RULES, THEIRS, UNITS
from footy.postmortem import (A_LITTLE, A_LOT, RECENT, beaten_by, day, last_matches, league_averages, possessive, problems)
from footy.preview import match_id
from footy.ratings import LEAGUE_NAMES, MEASURES, MIN_MATCHES, by_team, can_drive, load_rows, rate_league

DEFAULT_OUT = PREDICTIONS.with_name("gameplans.json")
MAX_POINTS = 4
MIN_POINTS = 2
CLOSE = 0.15   # duel: the ranks are even if they differ by less than this share of the league


class NoSource(Exception):
    """No results file could be read at all."""


# ---------------------------------------------------------------- Ranks

def quality(rating):
    """1 for the best in the league, 0 for the worst, so leagues of any size compare."""
    return 1 - (rating["rank"] - 1) / (rating["of"] - 1)


def level(rating):
    third = rating["of"] / 3
    return "strong" if rating["rank"] <= third else "weak" if rating["rank"] > 2 * third else "middling"


def in_league(name):
    return name if name in ("La Liga", "Serie A", "Ligue 1") else f"the {name}"


PLACES = ["the best", "second best", "third best", "fourth best", "fifth best", "sixth best"]
LAST_PLACES = ["the worst", "second worst", "third worst"]


def standing(rating, league):
    """A rank in words, such as "second worst in La Liga"."""
    where = in_league(league)
    if rating["below"] < len(LAST_PLACES):  # counted from the bottom, so ties are described fairly
        return f"{LAST_PLACES[rating['below']]} in {where}"
    if level(rating) == "strong":
        rank = rating["rank"]
        return f"{PLACES[rank - 1] if rank <= len(PLACES) else f'{ordinal(rank)} best'} in {where}"
    if level(rating) == "weak":
        return f"{ordinal(rating['rank'])} of {rating['of']} in {where}"
    return f"mid-table in {where}"


def name_league_once(text, *leagues):
    """"best in La Liga ... worst in La Liga" reads better without the second one."""
    for league in set(leagues):
        first, found, rest = text.partition(f" in {in_league(league)}")
        text = first + found + rest.replace(f" in {in_league(league)}", "")
    return text


def ordinal(number):
    ending = "th" if 10 <= number % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{ending}"


# ---------------------------------------------------------------- The plan

def pick(options, *seed):
    """The same wording every day for the same match, but not for every match."""
    return options[crc32("|".join(seed).encode()) % len(options)]


def number(value, name):
    return f"{value:.1f}" if name == "xg" else f"{value:.0f}"


def show(team, phrase, rating, mixed_leagues):
    digits = 1 if rating["value"] >= 3 else 2
    amount = phrase.format(f"{rating['value']:.{digits}f}")
    where = f" in {in_league(team['competition'])}" if mixed_leagues else ""
    return (f"{team['name']} {amount} per match ({ordinal(rating['rank'])} of {rating['of']}{where}, "
            f"league average {rating['average']:.{digits}f})")


def real_example(name, us, them, attacking):
    """A sentence about a match that shows the opponent doing this, or about the last meeting."""
    if name == "second half":
        side, theirs = ("against", "second_half_against") if attacking else ("for", "second_half_for")
        recent = [row for row in them["rows"][-RECENT:] if row[f"half_{side}"] is not None]
        times = sum(row[f"goals_{side}"] > row[f"half_{side}"] for row in recent)
        often, high = times * 2 > len(recent), them["ratings"][theirs]["value"] > them["ratings"][theirs]["average"]
        if often != high:  # a few big scores made the average, so the count would only confuse
            return ""
        return f"{them['name']} have {'conceded' if attacking else 'scored'} after the break in {times} of their last {len(recent)} matches."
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
            f"{fewer if attacking else 'more'} in {times} of their last {len(recent)} matches.")


def link_sentences(us, them, slot):
    """What went wrong lately, for either side, that belongs to this kind of point."""
    family, attacking = slot
    for team, wanted, version in ((us, (family, attacking), 1), (them, (family, not attacking), 2)):
        for problem in team["problems"]:
            link = LINKS.get(problem["title"])
            if link and link[0] == wanted and link[version]:
                yield link[version].format(name=team["name"], count=problem["count"], of=problem["of"])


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
    if not extra and basis == PROBLEM and name in UNITS:
        extra = how_often(name, us, attacking)
    extra = extra or real_example(name, us, them, attacking)
    our_phrase, their_phrase = (meeting.makes, meeting.allows) if attacking else (meeting.allows, meeting.makes)
    text = name_league_once(text, us["competition"], them["competition"])
    return {"title": title if isinstance(title, str) else title[name], "text": f"{text} {extra}".strip(),
            "evidence": f"{show(us, our_phrase, ours, mixed)}; {show(them, their_phrase, theirs, mixed)}",
            "basis": basis, "sample": min(len(us["rows"]), len(them["rows"])), "measures": [our_key, their_key],
            "score": score, "slot": slot}


def disagree(ratings, side):
    """True if a team is strong on one kind of chance and weak on another."""
    keys = [getattr(meeting, side) for meeting in MEETINGS.values() if meeting.family == "chances"]
    return {"strong", "weak"} <= {level(ratings[key]) for key in keys if key in ratings}


def candidates(us, them, attacking):
    """(score, name, our rating, their rating) for each kind of number both teams have.

    The score is higher when the ranks are far from average, and when the
    measure has gone with later results. If a team's shots and chances point
    in opposite directions, only the chances (xG) are used.
    """
    our_side, their_side = ("attack", "defence") if attacking else ("defence", "attack")
    has_xg = getattr(MEETINGS["xg"], our_side) in us["ratings"] and getattr(MEETINGS["xg"], their_side) in them["ratings"]
    mixed = has_xg and (disagree(us["ratings"], our_side) or disagree(them["ratings"], their_side))
    for name, meeting in MEETINGS.items():
        if mixed and name in ("shots", "target"):
            continue
        our_key, their_key = getattr(meeting, our_side), getattr(meeting, their_side)
        if our_key in us["ratings"] and their_key in them["ratings"] and can_drive(our_key) and can_drive(their_key):
            ours, theirs = us["ratings"][our_key], them["ratings"][their_key]
            score = (abs(quality(ours) - 0.5) * MEASURES[our_key].matters
                     + abs(quality(theirs) - 0.5) * MEASURES[their_key].matters)
            yield score, name, ours, theirs


def make_plan(us, them):
    """Two to four points for one team against this opponent, strongest first."""
    seed = (us["name"], them["name"])
    best = {}
    for attacking in (True, False):
        for score, name, ours, theirs in candidates(us, them, attacking):
            slot = (MEETINGS[name].family, attacking)
            rule = RULES[slot].get((level(ours), level(theirs)))
            if rule and (slot not in best or score > best[slot]["score"]):
                basis, title, wordings = rule
                best[slot] = make_point(us, them, name, attacking, basis, title, pick(wordings, *seed, name), score)
    points = sorted(best.values(), key=lambda point: -point["score"])[:MAX_POINTS]
    return sorted(points + fallback_points(us, them, points), key=lambda point: -point["score"])


def fallback_points(us, them, points):
    """Fill up to two points when neither side stands out, without pretending that one does."""
    found, taken = [], {point["slot"] for point in points}
    for attacking in (True, False, True, False):
        choices = [choice for choice in candidates(us, them, attacking) if (MEETINGS[choice[1]].family, attacking) not in taken]
        if len(points) + len(found) >= MIN_POINTS or not choices:
            continue
        if attacking:  # their least good defensive number
            score, name, *_ = min(choices, key=lambda choice: quality(choice[3]))
            rule = THEIRS, "Look for small gains", "A smaller opening, but still one to try: {them} are {their_rank} for {allowed}."
        else:          # their best attacking one
            score, name, *_ = max(choices, key=lambda choice: quality(choice[3]))
            rule = PROBLEM, "Keep an eye on their attack", "One number to watch in {possessive_them} attack is {made}, where they are {their_rank}."
        found.append(make_point(us, them, name, attacking, *rule, score))
        taken.add(found[-1]["slot"])
    return found


def write_headline(home, away):
    """What the match is most likely to turn on: the most lopsided or extreme meeting."""
    found = [(score, name, attacker, defender)
             for attacker, defender in ((home, away), (away, home))
             for score, name, ours, theirs in candidates(attacker, defender, True)
             if MEETINGS[name].family == "chances" and (level(ours), level(theirs)) in HEADLINES]
    if not found:
        return f"Neither {home['name']} nor {away['name']} stand out in anything that tends to last, so small things may settle it."
    _, name, att, dfn = max(found, key=lambda item: item[0])
    meeting = MEETINGS[name]
    ours, theirs = att["ratings"][meeting.attack], dfn["ratings"][meeting.defence]
    text = pick(HEADLINES[level(ours), level(theirs)], home["name"], away["name"]).format(
        att=att["name"], dfn=dfn["name"], possessive_att=possessive(att["name"]), possessive_dfn=possessive(dfn["name"]),
        att_rank=standing(ours, att["competition"]), dfn_rank=standing(theirs, dfn["competition"]),
        made=meeting.made, allowed=meeting.allowed)
    return name_league_once(text, home["competition"], away["competition"])


def make_duels(home, away):
    """Rank against rank: who has the better of each meeting on paper."""
    pairs = []
    for name, label in (("xg", "chances"), ("target", "shots on target"), ("corners", "corners")):
        for side, att, dfn in (("home", home, away), ("away", away, home)):
            keys = MEETINGS[name].attack, MEETINGS[name].defence
            pairs.append((f"{side}_{name}", f"{att['name']} {label} v {dfn['name']} defence",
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

def describe_team(team, side, opponent):
    rows = team["rows"]
    return {
        "name": team["name"], "side": side, "competition": team["competition"],
        "matches_used": len(rows), "data_through": f"{rows[-1]['date']:%Y-%m-%d}",
        "last_matches": last_matches(rows, team["averages"]),
        "problems": team["problems"],
        "beaten_by": beaten_by(rows, team["spreads"], opponent["name"], opponent["ratings"]),
        "plan": [{key: value for key, value in point.items() if key not in ("score", "slot")}
                 for point in make_plan(team, opponent)],
        "ratings": [{"key": key, "label": MEASURES[key].label, "unit": MEASURES[key].unit, "value": rating["value"],
                     "rank": rating["rank"], "of": rating["of"], "league_average": rating["average"]}
                    for key, rating in team["ratings"].items()],
    }


def make_gameplan(code, fixture, home, away):
    """The whole plan for one match, or a reason why there is none."""
    for team in (home, away):
        if len(team["rows"]) < MIN_MATCHES:
            return None, f"{team['name']} have played only {len(team['rows'])} league matches this season"
    for team in (home, away):
        team["problems"] = problems(team["rows"], team["league_rows"], team["averages"])
    teams = [describe_team(home, "home", away), describe_team(away, "away", home)]
    if min(len(team["plan"]) for team in teams) < MIN_POINTS:
        return None, "too few statistics in the results files"
    if home["competition"] != away["competition"]:
        for team in teams:
            team["plan"][0]["text"] += " The two sides play in different leagues, so their ranks can't be compared directly."
    return {"id": match_id(code, fixture), "league": code, "date": fixture["date"], "home": home["name"], "away": away["name"],
            "headline": write_headline(home, away), "duels": make_duels(home, away), "teams": teams}, None


class Sources:
    """This season's results files, each read once, cut off at the date of a match."""

    def __init__(self):
        self.files, self.failed, self.cut = {}, {}, {}

    def read(self, code):
        if code not in self.files:
            try:
                self.files[code] = load_rows(code, CURRENT_SEASON)
            except Exception as error:  # networks and parsers fail in many ways
                print(f"warning: no statistics for {LEAGUE_NAMES[code]}: {describe(error)}", file=sys.stderr)
                self.files[code], self.failed[code] = [], describe(error)
        return self.files[code]

    def before(self, code, date):
        """The league as it stood before a day: nothing later is ever used."""
        if (code, date) not in self.cut:
            rows = [row for row in self.read(code) if row["date"] < pd.Timestamp(date)]
            averages, spreads = league_averages(rows)
            self.cut[code, date] = rows, by_team(rows), rate_league(rows), averages, spreads
        return self.cut[code, date]

    def find_team(self, name, code, date):
        """(team, None), or (None, why not). A Champions League team is looked up in every league file."""
        codes = MAIN_LEAGUES if code == CL else [code]
        for league in codes:
            rows, teams, ratings, averages, spreads = self.before(league, date)
            if name in teams:
                return {"name": name, "competition": LEAGUE_NAMES[league], "rows": teams[name], "ratings": ratings[name],
                        "league_rows": rows, "averages": averages, "spreads": spreads}, None
        failed = [LEAGUE_NAMES[league] for league in codes if league in self.failed]
        reason = f"no league statistics for {name}"
        return None, reason + (f"; could not read {', '.join(failed)}" if failed else "")


def build(predictions):
    sources, plans, left_out = Sources(), [], []
    for league in predictions["leagues"]:
        made = 0
        for fixture in league["fixtures"]:
            found = [sources.find_team(fixture[side], league["code"], fixture["date"]) for side in ("home", "away")]
            plan, reason = None, "; ".join(why for _, why in found if why)
            if not reason:
                plan, reason = make_gameplan(league["code"], fixture, *(team for team, _ in found))
            if plan:
                plans.append(plan)
                made += 1
            else:
                left_out.append({"id": match_id(league["code"], fixture), "reason": reason})
        print(f"{league['name']}: {made} of {len(league['fixtures'])} fixtures have a game plan")
    if sources.files and len(sources.failed) == len(sources.files):
        raise NoSource("no results file could be read")
    return {"generated_at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}", "plans": plans, "left_out": left_out}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--predictions", type=Path, default=PREDICTIONS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    try:
        result = build(json.loads(args.predictions.read_text(encoding="utf-8")))
        write_atomically(args.out, json.dumps(result, ensure_ascii=False, allow_nan=False) + "\n")
    except (NoSource, OSError, ValueError, KeyError) as error:
        print(f"error: {describe(error)}", file=sys.stderr)
        return 1
    print(f"Wrote {args.out}: {len(result['plans'])} game plans, {len(result['left_out'])} fixtures left out")
    return 0


if __name__ == "__main__":
    sys.exit(main())
