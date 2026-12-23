"""Looks for opposite claims in one game plan: within a team, and between the two.

Used by test_approach.py on made-up leagues. To check the real file:

    python3 tests/consistency.py site/data/gameplans.json [site/data/lineups.json]
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from footy.pack import with_full_names

# Said by anyone about the match as a whole.
TIGHT = r"one goal could be worth a lot|decided by one goal|Chances should be few|expect a slow start|one goal (might|could) be enough|might settle it"
LOOSE = r"unlikely to be the end of it|could open up|could be open whatever"
# Said about one team, whose name is filled in.
HARMLESS = [r"{x} are not expected to score many", r"{x} offer little going forward", r"With {xs} attack this quiet",
            r"{x} failed to score in .{{0,60}} so a clean sheet is a fair target", r"{xs} attack has not been one to fear",
            r"from {x}, so a way back is possible but not likely", r"{x} can be crowded high up the pitch",
            r"crowd {x} high up the pitch"]
DANGEROUS = [r"{x} should still get chances", r"from {x}, so a way back is likely enough", r"harder test than usual: {x} are",
             r"because {x} can still score", r"open the door to {x}", r"that is when {x} need watching"]
# Within one team's own card and plan.
CAUTIOUS_PLANS = {"Protect the box first", "Stay compact and break", "Stand firm and pick your moments", "Win the patient game",
                  "Stay in it, then go late", "Stay level, then push", "Keep it close and use the corners"}
BOLD = r"Leave only two or three back|Step up and squeeze|Win it back within a few seconds|Play at a high tempo|bold with the ball|Take a few more risks|Trust the attack|Commit one more player|Start fast|Win the first ten minutes|Go early and go often|Go for the early goal|hold a high line"
TIMID = r"Get eight players behind the ball|Defend in two tight lines|Play the first twenty minutes safely|Nothing clever in the opening spell"


def texts(team):
    card = team["tactics"]
    return " ".join([card["approach"]["name"], card["approach"]["text"], *(point["title"] + ". " + point["text"] for point in team["plan"]),
                     *(entry["do"] + " " + entry["because"] for entry in card["instructions"])])


def said_about(name, patterns, text):
    whose = re.escape(f"{name}'" if name.endswith("s") else f"{name}'s")
    return [match.group() for pattern in patterns if (match := re.search(pattern.format(x=re.escape(name), xs=whose), text))]


def contradictions(plan):
    """A list of sentences, empty if the plan tells one story."""
    found, both = [], " ".join(map(texts, plan["teams"])) + " " + (plan["teaser"] or "") + " " + plan["headline"]
    tight, loose = re.search(TIGHT, both), re.search(LOOSE, both)
    if tight and loose:
        found.append(f"goals: {tight.group()!r} and {loose.group()!r}")
    for team in plan["teams"]:
        harmless, dangerous = said_about(team["name"], HARMLESS, both), said_about(team["name"], DANGEROUS, both)
        if harmless and dangerous:
            found.append(f"{team['name']}: {harmless[0]!r} and {dangerous[0]!r}")
        cautious = team["tactics"]["approach"]["name"] in CAUTIOUS_PLANS
        clash = re.search(BOLD if cautious else TIMID, texts(team))
        if clash:
            found.append(f"{team['name']}: {team['tactics']['approach']['name']!r} and {clash.group()!r}")
        titles = {point["title"] for point in team["plan"]}
        if titles & {"An easier day for the defence", "Build on the defence"} and "Protect the box first" in texts(team):
            found.append(f"{team['name']}: protect the box, but {titles}")
    return found


def against_the_forecast(plan):
    """Headline and teaser must agree with the chances of winning quoted in the tactics."""
    words = f"{plan['headline']} {plan['teaser'] or ''}"
    evidence = plan["teams"][0]["tactics"]["approach"]["evidence"]
    chance = {team["name"]: int(re.search(re.escape(team["name"]) + r" win (\d+)%", evidence)[1]) for team in plan["teams"]}
    (one, first), (two, second) = chance.items()
    found = []
    for name, other in ((one, two), (two, one)):
        praised = re.search(rf"{re.escape(name)} (come into this as|are( still)?) (the )?(favourites|likelier winners)|yet they are still favourites to beat {re.escape(other)}", words)
        if praised and chance[name] <= chance[other]:
            found.append(f"{praised.group()!r}, but the forecast is {chance}")
    if re.search("about as likely|hardly separate", words) and abs(first - second) > 4:
        found.append(f"called close, but the forecast is {chance}")
    return found


def misfits(team, formation):
    """Instructions that name a shape the predicted formation doesn't have."""
    rows = [int(part) for part in formation.split("-")]
    text = " ".join(entry["do"] for entry in team["tactics"]["instructions"])
    wrong = {r"banks of four": rows[0] != 4, r"(?<!the space behind the )full-back": rows[0] != 4, r"wing-back": rows[0] == 4,
             r"Five across the back": rows[0] != 5, r"second striker": rows[-1] != 1, r"wide defender": True}
    return [f"{team['name']} ({formation}): {pattern}" for pattern, bad in wrong.items() if bad and re.search(pattern, text.replace("behind the wing-backs", ""))]


# Question checks: short pub-chat hook, no banned words, no invented scores.
BANNED_QUESTION = re.compile(
    r"\b(?:how\b.+\bcan win|deep dive|finally|ever|bet|bets|betting|odds|bookie|bookies|bookmaker|bookmakers|"
    r"wager|stake|punter|punters|injury|injuries|injured|fit|fitness|sidelined|suspended|suspension|"
    r"lineup|line-up|likely score|predict|predicted|prediction|forecast)\b",
    re.I,
)


def question_problems(plan):
    """Checks for the per-match question: present, short, ends in '?', no invented scores or banned words."""
    question = plan.get("question")
    if not isinstance(question, str) or not question.strip():
        return ["missing question"]
    found = []
    if not question.endswith("?"):
        found.append(f"question does not end in '?': {question!r}")
    full = with_full_names(question)
    if len(full) > 60:
        found.append(f"question too long ({len(full)} chars): {full!r}")
    if banned := BANNED_QUESTION.search(question):
        found.append(f"question uses banned wording {banned.group()!r}: {question!r}")
    real_scores = {
        f"{row['goals_for']}-{row['goals_against']}"
        for team in plan.get("teams", [])
        for row in team.get("last_matches", [])
        if row.get("goals_for") is not None and row.get("goals_against") is not None
    }
    for match in re.finditer(r"\b\d+[-–]\d+\b", question):
        score = match.group().replace("–", "-")
        if score not in real_scores:
            found.append(f"question has score {match.group()!r} not in last ten matches: {question!r}")
    return found


def main(plans, lineups=None):
    shapes = {}
    if lineups:
        shapes = {entry["id"]: {team["side"]: team["formation"] for team in entry["teams"]} for entry in json.loads(Path(lineups).read_text())["lineups"]}
    plans = json.loads(Path(plans).read_text())["plans"]
    problems = 0
    seen_questions = {}
    for plan in plans:
        found = contradictions(plan) + against_the_forecast(plan) + question_problems(plan)
        question = plan.get("question")
        if isinstance(question, str) and question.strip():
            full = with_full_names(question)
            if full in seen_questions:
                found.append(f"duplicate question {full!r} (same as {seen_questions[full]})")
            else:
                seen_questions[full] = plan["id"]
        for team in plan["teams"]:
            if shapes.get(plan["id"], {}).get(team["side"]):
                found += misfits(team, shapes[plan["id"]][team["side"]])
        for problem in found:
            problems += 1
            print(f"{plan['id']}: {problem}")
    print(f"{len(plans)} matches, {problems} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
