"""Saves the game plans before kickoff, and marks them against the results.

    python3 -m footy.plan_ledger [--plans FILE] [--ledger FILE] [--marks FILE]

Run it after footy.gameplan. It adds the plans of matches one to three days ahead to
ledger/plans.jsonl, one line per match, and never changes a line that is there. Then it
marks every saved plan whose match has been played, in ledger/plan_marks.csv.

What is marked are the two averages behind a point, for example "Brighton should have more
chances than usual here", not its wording, which can lean the other way. Whether the
advice would have worked can't be measured: no team followed it. The rules are in docs/gameplan.md, under "Marking the plans".
"""
import argparse
import csv
import io
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from footy.build import CURRENT_SEASON, ROOT, describe, write_atomically
from footy.europe import CL
from footy.gameplan_words import MEETINGS
from footy.ratings import load_champions_league, load_rows

PLANS = ROOT / "site" / "data" / "gameplans.json"
LEDGER = ROOT / "ledger" / "plans.jsonl"
MARKS = ROOT / "ledger" / "plan_marks.csv"
FIRST_DAY, LAST_DAY = 1, 3   # days ahead, as for the forecasts in footy/build.py
CLEAR = 0.1      # the expected number is this far from the average, as a share of it, or there is nothing clear to mark
ENOUGH = 100     # marked readings before the share that came true means much
COLUMNS = ["date", "league", "home", "away", "team", "number", "expected", "average", "actual", "expects", "came_true"]


# ---------------------------------------------------------------- What the numbers in a plan expect

def readings(home, away, plans):
    """What the numbers behind a plan expect: [{"team", "number", "expected", "average"}], each once per match.

    A point such as "Fulham allow a lot of chances and Brighton create a lot" expects many
    Brighton chances. Expected is Brighton's average plus Fulham's, minus the league's.
    Teams rated in different leagues have no shared average, so nothing is expected there.
    """
    if home["competition"] != away["competition"]:
        return []
    found = {}
    for us, them, plan in ((home, away, plans[0]), (away, home, plans[1])):
        for point in plan:
            for name, meeting in MEETINGS.items():
                if set(point["measures"]) != {meeting.attack, meeting.defence}:
                    continue
                attacker, defender = (us, them) if point["measures"][0] == meeting.attack else (them, us)
                made, allowed = attacker["ratings"][meeting.attack], defender["ratings"][meeting.defence]
                found[attacker["name"], name] = {
                    "team": attacker["name"], "number": name, "expected": round(made["exact"] + allowed["exact"] - made["average"], 2),
                    "average": round(made["average"], 2)}
    return list(found.values())


# ---------------------------------------------------------------- Saving

def read_ledger(path):
    """The saved plans, oldest first. A damaged file is an error: it must never be written over."""
    if not path.exists():
        return []
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").removesuffix("\n").split("\n"), start=1):
        try:
            row = json.loads(line)
            key(row), row["readings"], date.fromisoformat(row["date"]), day_of(row["recorded_at"])
        except (ValueError, KeyError, TypeError) as error:
            raise ValueError(f"{path.name}, line {number}: {describe(error)}") from error
        rows.append(row)
    return rows


def key(row):
    """A match that moves to another day gets a new plan, so the date belongs to it."""
    return row["id"], row["date"]


def day_of(stamp):
    return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").date()


def to_save(plan, recorded_at):
    """What the page advised, without the statistics around it."""
    return {
        "recorded_at": recorded_at, **{field: plan[field] for field in ("id", "league", "date", "home", "away", "headline", "readings")},
        "teams": [{
            "name": team["name"],
            "plan": [{field: point[field] for field in ("title", "text", "evidence")} for point in team["plan"]],
            "approach": {field: team["tactics"]["approach"][field] for field in ("name", "text")},
            "instructions": [{field: item[field] for field in ("phase", "do", "because")} for item in team["tactics"]["instructions"]],
        } for team in plan["teams"]]}


def today():
    return datetime.now(timezone.utc).date()


def save(path, content):
    """Append the plans of matches one to three days after they were made. The first plan saved stays.

    A match must also still be ahead today, or an old plans file could be saved after the result.
    """
    made, saved = content["generated_at"], {key(row) for row in read_ledger(path)}
    new = [to_save(plan, made) for plan in content["plans"]
           if FIRST_DAY <= (date.fromisoformat(plan["date"]) - day_of(made)).days <= LAST_DAY
           and date.fromisoformat(plan["date"]) > today() and key(plan) not in saved]
    if new:
        before = path.read_text(encoding="utf-8") if path.exists() else ""
        if before and not before.endswith("\n"):
            before += "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        write_atomically(path, before + "".join(json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n" for row in new))
    return new


# ---------------------------------------------------------------- Marking

def actual(row, name):
    """What the attacking team had in this match, or None if the results files don't say."""
    if name == "second half":
        return None if None in (row["goals_for"], row["half_for"]) else row["goals_for"] - row["half_for"]
    return row[f"{name}_for"]


def mark(saved, results):
    """One entry per reading of a match that has been played. results: {league: rows of footy.ratings}."""
    played = {(league, f"{row['date']:%Y-%m-%d}", row["team"], row["opponent"]): row for league, rows in results.items() for row in rows}
    marks = []
    for plan in saved:
        if day_of(plan["recorded_at"]) >= date.fromisoformat(plan["date"]):
            continue  # not written down before the day of the match
        for reading in plan["readings"]:
            team = reading["team"]
            row = played.get((plan["league"], plan["date"], team, plan["away"] if team == plan["home"] else plan["home"]))
            happened = actual(row, reading["number"]) if row else None
            if happened is None or not reading["average"]:
                continue
            gap = round((reading["expected"] - reading["average"]) / reading["average"], 6)  # so that exactly 10% counts
            expects = "average" if abs(gap) < CLEAR else "more" if gap > 0 else "fewer"
            came_true = "" if expects == "average" else "yes" if (happened > reading["average"]) == (expects == "more") else "no"
            marks.append({**{field: plan[field] for field in ("date", "league", "home", "away")}, **reading,
                          "actual": round(happened, 2), "expects": expects, "came_true": came_true})
    return marks


def summary(marks):
    """How often the numbers behind the plans pointed the right way, beside always guessing "fewer" or always "more", whichever did better."""
    clear = [entry for entry in marks if entry["came_true"]]
    if not clear:
        return f"No clear reading to mark yet ({len(marks)} expected about the average)."
    right = sum(entry["came_true"] == "yes" for entry in clear)
    more = sum(entry["actual"] > entry["average"] for entry in clear)
    matches = len({(entry["date"], entry["home"]) for entry in clear})
    text = (f"The numbers behind the plans pointed the right way {right} of {len(clear)} times ({right / len(clear):.0%}), in {matches} {'match' if matches == 1 else 'matches'}. "
            f"The same guess every time would get {max(more, len(clear) - more) / len(clear):.0%}.")
    return text if len(clear) >= ENOUGH else f"{text} That is weak evidence: fewer than {ENOUGH} so far."


def load_results(leagues):
    """{league: rows}. A league that can't be read is marked another day."""
    results = {}
    for league in sorted(leagues):
        try:
            results[league] = load_champions_league() if league == CL else load_rows(league, CURRENT_SEASON)
        except Exception as error:  # networks and parsers fail in many ways
            print(f"warning: no results for {league}: {describe(error)}", file=sys.stderr)
    return results


def read_marks(path):
    """The marks written earlier. They stay when a source fails or only has a newer season."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as file:
        return [{**row, **{field: float(row[field]) for field in ("expected", "average", "actual")}} for row in csv.DictReader(file)]


def merge(old, new):
    """The new marks replace the old ones of the same number, because results files get corrected."""
    entries = {tuple(entry[field] for field in ("date", "league", "home", "away", "team", "number")): entry for entry in [*old, *new]}
    return sorted(entries.values(), key=lambda entry: entry["date"])


def to_csv(marks):
    text = io.StringIO()
    writer = csv.DictWriter(text, COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(marks)
    return text.getvalue()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plans", type=Path, default=PLANS)
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument("--marks", type=Path, default=MARKS)
    args = parser.parse_args(argv)
    try:
        new = save(args.ledger, json.loads(args.plans.read_text(encoding="utf-8")))
        print(f"Saved {len(new)} new plans in {args.ledger}")
        saved = read_ledger(args.ledger)
        marks = merge(read_marks(args.marks), mark(saved, load_results({plan["league"] for plan in saved})))
        if marks:
            write_atomically(args.marks, to_csv(marks))
        print(summary(marks))
    except (OSError, ValueError, KeyError) as error:
        print(f"error: {describe(error)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
