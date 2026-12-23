"""Builds the example match report: Barcelona v Real Madrid, 11 May 2025.

    python3 -m footy.report [--out FILE] [--cache DIR]

The report is written as if on the day before the match, then compared with
what happened. See docs/match-report.md for how each number is worked out.
"""
import argparse
import json
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

import data
from footy import tactics
from footy.build import SourceError, describe, predict_fixture, write_atomically
from footy.collect import CACHE, RECENT_MATCHES, REPORT_DATE, REPORT_TEAMS, teams_of
from footy.model import fit_model, form_history
from footy.tactics import CacheError

DEFAULT_OUT = Path(__file__).resolve().parent.parent / "site" / "data" / "report.json"
SEASON = "2425"
HOME, AWAY = 529, 541
NAMES = {HOME: "Barcelona", AWAY: "Real Madrid"}
HEAD_TO_HEADS = 5

# When is a number worth a sentence? These are judgement calls, not statistical
# tests: ten matches are too few to prove much.
WEAK_SAMPLE = 5              # fewer matches than this must be called weak evidence
MIN_GOALS = 6                # shares of fewer goals than this mean little
BIG_HALF_SHARE = 0.6         # this share of goals in one half is lopsided
# With goals spread evenly, a third come after minute 60. This few happens by
# chance about once in ten.
FEW_LATE_GOALS, MIN_CONCEDED = 0.1, 10
MANY_XG = 1.8                # expected goals per match: a lot created...
FEW_XG = 1.0                 # ...and little allowed
LEAKY_XG = 1.3               # allowed per match: a defence giving up chances
MIN_WINS = 3                 # before saying what most wins were like
MIN_COMEBACKS = 2            # wins after trailing, to call it a habit
MIN_TRAILED = 3              # matches spent behind, to call it a weakness
MANY_NARROW_WINS = 0.6       # share of wins that came by a single goal
MIN_FORMATION_MATCHES = 3    # to compare a formation with the others
LEAKY_FORMATION = 1.5        # concedes this many times as often as the others
UNSETTLED_SHARE = 0.4        # favourite formation used in no more than this share
MIN_STATE_MATCHES = 2        # matches with a change at a given score
GOOD_AFTER_CHANGES = 3       # goal difference after changes worth repeating
MANY_LATE_DECIDERS = 0.5     # share of head-to-heads won after being level late


# ---------------------------------------------------------------- Prediction

def predict_score():
    """(prediction, date of the last result used), from our Dixon-Coles model."""
    kickoff_day = pd.Timestamp(REPORT_DATE)
    try:
        results = data.load_matches("SP1", [s for s in data.SEASONS if s <= SEASON])
        results = results[results["date"] < kickoff_day]  # nothing from the day or later
        for team in NAMES.values():
            if team not in set(results["home"]) | set(results["away"]):
                raise ValueError(f"no earlier results for {team}")
        model = fit_model(results, kickoff_day, SEASON)
    except Exception as error:  # networks and parsers fail in many ways
        raise SourceError(f"could not predict from SP1 results: {describe(error)}") from error
    match = SimpleNamespace(date=kickoff_day, time=None, home=NAMES[HOME], away=NAMES[AWAY])
    prediction = predict_fixture(model, match, form_history(results), kickoff_day)
    return ({key: prediction[key] for key in ("probs", "expected_goals", "likely_score", "top_scores")},
            f"{results['date'].max():%Y-%m-%d}")


# ---------------------------------------------------------------- Insights

def insight(kind, text, evidence, sample, condition=None):
    if sample < WEAK_SAMPLE:
        matches = "one match" if sample == 1 else f"{sample} matches"
        text += f" This is weak evidence: it rests on only {matches}."
    return {"kind": kind, "condition": condition, "text": text, "evidence": evidence, "sample": sample}


def collect_facts(matches, team, name):
    """Every number the rules below look at, for one team."""
    periods = tactics.goals_by_period(matches, team)

    def goals(side, first, last):
        return sum(p[side] for p in periods[first:last])

    return {
        "name": name,
        # The previews replace these three with ones based on the league average.
        "many_xg": MANY_XG, "few_xg": FEW_XG, "leaky_xg": LEAKY_XG,
        "matches": len(matches),
        **tactics.record(matches, team),
        "first_half_for": goals("goals_for", 0, 3), "first_half_against": goals("goals_against", 0, 3),
        "second_half_for": goals("goals_for", 3, 6), "second_half_against": goals("goals_against", 3, 6),
        "against_after_60": goals("goals_against", 4, 6),
        "against_after_75": goals("goals_against", 5, 6),
        "formations": tactics.formations(matches, team),
        "expected_formation": tactics.choose_formation(matches, team),
        "states": {row["state"]: row for row in tactics.substitutions(matches, team, {})["by_state"]},
        **tactics.key_facts(matches, team),
    }


def second_half_team(facts):
    return (facts["goals_for"] >= MIN_GOALS
            and facts["second_half_for"] >= BIG_HALF_SHARE * facts["goals_for"]
            and facts["second_half_for"] > facts["second_half_against"])


def first_half_team(facts):
    return (facts["goals_for"] >= MIN_GOALS
            and facts["first_half_for"] >= BIG_HALF_SHARE * facts["goals_for"]
            and facts["first_half_for"] > facts["first_half_against"])


def has_chance_data(facts):
    return facts["stats_matches"] >= WEAK_SAMPLE


def comes_back(facts):
    return facts["won_after_trailing"] >= MIN_COMEBACKS


def strengths(us):
    found = []
    if has_chance_data(us) and us["xg_for"] >= us["many_xg"]:
        text = ("They control the chances at both ends: plenty created, not much allowed."
                if us["xg_against"] <= us["few_xg"] else
                "They make enough good chances to trouble anyone, whatever the final scores say.")
        found.append(insight(
            "strength", text,
            f"{us['xg_for']:.1f} expected goals per match for, {us['xg_against']:.1f} against",
            us["stats_matches"]))
    if second_half_team(us):
        found.append(insight(
            "strength", "Their goals come after the break, so a quiet first half says little about how the match will end.",
            f"{us['second_half_for']} of {us['goals_for']} goals scored in the second half, "
            f"with {us['second_half_against']} conceded in it", us["matches"]))
    if first_half_team(us):
        found.append(insight(
            "strength", "They do most of their scoring before half-time.",
            f"{us['first_half_for']} of {us['goals_for']} goals scored in the first half, "
            f"with {us['first_half_against']} conceded in it", us["matches"]))
    return found


def weaknesses(us):
    found = []
    if has_chance_data(us) and us["xg_against"] >= us["leaky_xg"]:
        text = "Opponents get decent chances against them."
        if us["xg_wins"] >= MIN_WINS and us["xg_one_goal_wins"] >= MANY_NARROW_WINS * us["xg_wins"]:
            text += " Most of their wins were by a single goal, so the results look safer than the matches were."
        found.append(insight(
            "weakness", text,
            f"{us['xg_against']:.1f} expected goals allowed per match; "
            f"{us['xg_one_goal_wins']} of {us['xg_wins']} wins by one goal", us["stats_matches"]))
    if us["trailed"] >= MIN_TRAILED:
        rescued = us["won_after_trailing"]
        text = ("They do fall behind. They have got away with it every time, but it is a risk against a side that can protect a lead."
                if rescued == us["trailed"] else
                "They fall behind quite often, and have not come back to win any of those matches."
                if rescued == 0 else
                "They fall behind quite often, and do not always recover.")
        found.append(insight(
            "weakness", text,
            f"Trailed at some point in {us['trailed']} of {us['matches']} matches and won {rescued} of those",
            us["matches"]))
    return found


def misfits(us):
    """What has not worked: a leaky formation, no settled shape, leads slipping."""
    found = []
    for row in us["formations"]:
        others = us["matches"] - row["matches"]
        if row["formation"] == "unknown" or min(row["matches"], others) < MIN_FORMATION_MATCHES:
            continue
        rate = row["goals_against"] / row["matches"]
        other_goals = us["goals_against"] - row["goals_against"]
        if row["goals_against"] and rate >= LEAKY_FORMATION * other_goals / others:
            text = f"They have conceded more often in a {row['formation']}, though one bad afternoon can swing so small a count."
            if row["formation"] == us["expected_formation"]:
                text += " It is also the shape we expect them to use."
            found.append(insight(
                "misfit", text,
                f"{row['goals_against']} conceded in {row['matches']} matches with it, "
                f"{other_goals} in the other {others}", row["matches"]))
    known = [row for row in us["formations"] if row["formation"] != "unknown"]
    if (us["matches"] >= WEAK_SAMPLE and len(known) >= 4
            and known[0]["matches"] <= UNSETTLED_SHARE * us["matches"]):
        found.append(insight(
            "misfit", "There is no settled shape. That can be flexibility, but no version has had a long run.",
            f"{len(known)} different starting formations in {us['matches']} matches, "
            f"none used more than {known[0]['matches']} times", us["matches"]))
    ahead = us["states"].get("winning")
    if (ahead and ahead["matches"] >= MIN_STATE_MATCHES
            and ahead["goals_for_after"] + ahead["goals_against_after"] >= MIN_GOALS
            and ahead["goals_against_after"] > ahead["goals_for_after"]):
        won = us["won_after_changing_ahead"]
        found.append(insight(
            "misfit", "After they make changes while ahead, the next goals have tended to go to the opponent. "
                      f"They still won {'all' if won == ahead['matches'] else won} of these {ahead['matches']} matches.",
            after_changes(ahead), ahead["matches"]))
    return found


def after_changes(row):
    return (f"{row['goals_for_after']} scored and {row['goals_against_after']} conceded in "
            f"{row['minutes_after']} minutes after the first change made while {row['state']}")


def approaches(us, them):
    """Our strengths set against their weaknesses."""
    found = []
    sample = min(us["matches"], them["matches"])
    if (has_chance_data(us) and has_chance_data(them)
            and us["xg_for"] >= us["many_xg"] and them["xg_against"] >= them["leaky_xg"]):
        found.append(insight(
            "tactic", f"Play to create chances rather than to protect a point. {us['name']} make a lot of them, "
                      f"and {them['name']} have been allowing them.",
            f"{us['name']} create {us['xg_for']:.1f} expected goals per match; "
            f"{them['name']} allow {them['xg_against']:.1f}",
            min(us["stats_matches"], them["stats_matches"])))
    halves = (f"Second-half goals: {us['name']} {us['second_half_for']} scored, {us['second_half_against']} conceded; "
              f"{them['name']} {them['second_half_for']} scored, {them['second_half_against']} conceded")
    if second_half_team(us) and not second_half_team(them):
        found.append(insight(
            "tactic", f"Be patient. Level at half-time is a good position, because the second half has been "
                      f"{us['name']}'s stronger one and {them['name']}'s quieter one."
            if first_half_team(them) else
            f"Be patient. Level at half-time is a good position, because {us['name']} usually finish stronger.",
            halves, sample))
    if second_half_team(them) and not second_half_team(us):
        text = f"Start fast and try to lead at the break, because {them['name']} are strongest after it."
        if first_half_team(us):
            text += f" It also suits {us['name']}, who score mostly in first halves."
        found.append(insight("tactic", text, halves, sample))
    return found


def tweaks(us, them, meetings):
    """What to change when the score changes."""
    found = []
    ahead, behind = us["states"].get("winning"), us["states"].get("losing")

    def worked(row):
        return (row and row["matches"] >= MIN_STATE_MATCHES
                and row["goals_for_after"] - row["goals_against_after"] >= GOOD_AFTER_CHANGES)

    if comes_back(them):
        found.append(insight(
            "tweak", f"Don't treat a one-goal lead as safe. {them['name']} have sometimes come back to win after falling behind.",
            f"{them['name']} trailed in {them['trailed']} of their last {them['matches']} matches "
            f"and won {them['won_after_trailing']} of those", them["trailed"], "Winning by one goal"))
    if worked(ahead):
        found.append(insight(
            "tweak", f"Use the bench from about minute {ahead['first_change_minute']}. "
                     "They have usually kept their lead healthy after making changes in front.",
            after_changes(ahead), ahead["matches"], "Winning after the hour"))
    if worked(behind):
        found.append(insight(
            "tweak", f"Go to the bench early, around minute {behind['first_change_minute']}, and keep attacking. "
                     "Matches have turned after changes made from behind, though the changes may not be the reason.",
            after_changes(behind), behind["matches"], "Losing around the hour"))
    elif (them["goals_against"] >= MIN_CONCEDED
          and them["against_after_60"] <= FEW_LATE_GOALS * them["goals_against"]):
        found.append(insight(
            "tweak", f"Make attacking changes before the hour instead of saving them for a late push. {them['name']} have conceded few of their goals late.",
            f"{them['name']} conceded {them['against_after_60']} of {them['goals_against']} goals after minute 60 "
            f"and {them['against_after_75']} after minute 75", them["matches"], "Losing early in the second half"))
    late = sum(decided_late(match) for match in meetings)
    if late and late >= MANY_LATE_DECIDERS * len(meetings):
        found.append(insight(
            "tweak", "Hold a change back for the last 15 minutes. Recent meetings have often had a late winner, for either side, although they go back several seasons and squads have changed.",
            f"{late} of the last {len(meetings)} meetings we have details for were level after 75 minutes and still had a winner",
            len(meetings), "Level with 15 minutes left"))
    return found


def decided_late(match):
    """Level after 75 minutes, but not at the end."""
    early = [goal.team == match.home for goal in match.goals if goal.minute <= 75]
    home, away = match.score(match.home)
    return 2 * sum(early) == len(early) and home != away


def find_insights(us, them, meetings):
    return (strengths(us) + weaknesses(us) + misfits(us)
            + approaches(us, them) + tweaks(us, them, meetings))


# ---------------------------------------------------------------- Putting it together

def describe_team(team, name, side, history, previous, last_match):
    matches = tactics.recent(history, team)
    if not matches:
        raise CacheError(f"no usable earlier matches for {name} in the cache")
    names = tactics.names_of(matches)
    formation, eleven = tactics.predict_lineup(matches, team, matches[-1].id == last_match)
    starts = [tactics.starter_ids(match, team) for match in matches]
    return {
        "name": name,
        "side": side,
        "matches_used": len(matches),
        "record": tactics.record(matches, team),
        "formations": tactics.formations(matches, team),
        "rotation": tactics.rotation(matches, team, previous, names),
        "predicted_lineup": {
            "formation": formation or "unknown",
            "players": [{"name": names[player], "position": position,
                         "starts": sum(player in eleven_ids for eleven_ids in starts)}
                        for player, position in eleven],
            "actual": None, "correct": None, "same_as_last_correct": None,  # see add_what_happened
        },
        "substitutions": tactics.substitutions(matches, team, names),
        "goals_by_period": tactics.goals_by_period(matches, team),
    }, {player for player, _ in eleven}


def head_to_head(fixtures, history):
    meetings = [f for f in tactics.finished(fixtures) if teams_of(f) == REPORT_TEAMS][-HEAD_TO_HEADS:]
    details = {match.id: match for match in history}
    rows = []
    for fixture in reversed(meetings):  # newest first
        home, away = fixture["teams"]["home"]["id"], fixture["teams"]["away"]["id"]
        match = details.get(fixture["fixture"]["id"])
        rows.append({
            "date": fixture["fixture"]["date"][:10], "home": NAMES[home], "away": NAMES[away],
            "home_goals": fixture["goals"]["home"], "away_goals": fixture["goals"]["away"],
            "home_formation": match.lineups[home].formation if match else None,
            "away_formation": match.lineups[away].formation if match else None,
        })
    ids = {f["fixture"]["id"] for f in meetings}
    return rows, [match for match in history if match.id in ids]


# True of every report, past or upcoming.
COMMON_NOTES = [
    "League matches only. Cup and Champions League games in between are not in the data, so extra rest or tiredness is invisible.",
    "Substitution rows count a match once for each score state in which the team made a change. Goals and minutes run "
    "from the first change in that state to full time, so the rows overlap and must not be added up.",
    "Minutes after a change are counted to minute 90, without stoppage time. Goals in stoppage time are included.",
    "Goals that follow a substitution are not proof that the substitution caused them.",
    "The lineup guess assumes that a player sent off in the previous league match, or absent from the last "
    f"{tactics.SQUAD_WINDOW} matchday squads, is unavailable. The data does not include injuries.",
    "Insights describe a small number of matches. They are ideas to discuss, not proven effects.",
]


def write_notes(teams, left_out):
    notes = [
        "Everything except the comparison with the real match uses only matches before 11 May 2025.",
        *COMMON_NOTES,
        "lineup_test covers the teams whose matches are downloaded, mostly Barcelona and Real Madrid so far. It needs at least "
        f"{tactics.MIN_TEST_HISTORY} earlier matches from the same season, including the latest one.",
    ]
    for team in teams:
        if team["matches_used"] < RECENT_MATCHES:
            notes.append(f"Only {team['matches_used']} earlier matches were available for {team['name']}.")
    for fixture, reason in left_out:
        sides = fixture["teams"]
        notes.append(f"Left out {sides['home']['name']} v {sides['away']['name']} on "
                     f"{fixture['fixture']['date'][:10]}: {reason}.")
    return notes


def add_what_happened(report, target, cache, elevens, history, previous):
    """The only place that looks at the match itself. Runs last."""
    report["actual"] = {"home_goals": target["goals"]["home"], "away_goals": target["goals"]["away"]}
    try:
        lineups = tactics.parse_lineups(tactics.read_detail(cache, "lineups", target["fixture"]["id"]))
        lineups = {team: lineups[team] for team in (HOME, AWAY)}
    except (KeyError, TypeError, AttributeError, ValueError):
        return  # not downloaded or damaged: the lineup comparison stays null
    names = tactics.names_of(history)  # the spelling used in the prediction
    for team, entry in zip((HOME, AWAY), report["teams"]):
        real = {player.id for player in lineups[team].starters}
        last = tactics.recent(history, team)[-1]
        entry["predicted_lineup"].update({
            "actual": {"formation": lineups[team].formation or "unknown",
                       "players": [names.get(p.id, p.name) for p in lineups[team].starters]},
            "correct": len(real & elevens[team]),
            "same_as_last_correct": len(real & tactics.starter_ids(last, team))
            if last.id == previous[team] else None,
        })


def build(cache):
    fixtures = tactics.load_fixtures(cache)
    target = next((f for f in tactics.finished(fixtures) if teams_of(f) == REPORT_TEAMS
                   and f["fixture"]["date"][:10] == REPORT_DATE), None)
    if target is None:
        raise CacheError(f"the match on {REPORT_DATE} is not in the fixtures files")

    # The one place where the future is cut off. Everything up to
    # add_what_happened() sees only `earlier` and what is loaded from it.
    earlier = [f for f in fixtures if f["fixture"]["date"][:10] < REPORT_DATE]
    history, left_out = tactics.load_history(cache, earlier)
    previous = tactics.previous_ids(earlier)
    last_match = {team: next((f["fixture"]["id"] for f in reversed(tactics.finished(earlier))
                              if team in teams_of(f)), None) for team in (HOME, AWAY)}

    described = {team: describe_team(team, NAMES[team], side, history, previous, last_match[team])
                 for team, side in ((HOME, "home"), (AWAY, "away"))}
    teams = [described[team][0] for team in (HOME, AWAY)]
    meetings, meeting_details = head_to_head(earlier, history)
    facts = {team: collect_facts(tactics.recent(history, team), team, NAMES[team]) for team in (HOME, AWAY)}
    teams[0]["insights"] = find_insights(facts[HOME], facts[AWAY], meeting_details)
    teams[1]["insights"] = find_insights(facts[AWAY], facts[HOME], meeting_details)
    prediction, data_through = predict_score()
    report = {
        "kind": "historical_example",
        "generated_at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}",
        "match": {"competition": data.LEAGUES["SP1"], "season": "2024/25", "date": REPORT_DATE,
                  "home": NAMES[HOME], "away": NAMES[AWAY]},
        "data_through": data_through,
        "prediction": prediction,
        "head_to_head": meetings,
        "teams": teams,
        "lineup_test": tactics.lineup_test(history, previous),
        "actual": None,
        "notes": write_notes(teams, left_out),
    }
    elevens = {team: described[team][1] for team in (HOME, AWAY)}
    add_what_happened(report, target, cache, elevens, history, last_match)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the example match report.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--cache", type=Path, default=CACHE, help="folder with the saved API answers")
    args = parser.parse_args(argv)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # pandas, about odd input files
            report = build(args.cache)
        write_atomically(args.out, json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    except (CacheError, SourceError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
