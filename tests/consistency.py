"""Looks for opposite claims in one game plan: within a team, and between the two.

Also checks that a plan is about both teams, that no weak number is called a
strength, that players are named for the place they hold, and that the page
doesn't repeat itself.

Used by test_approach.py on made-up leagues. To check the real file:

    python3 tests/consistency.py site/data/gameplans.json [site/data/lineups.json]
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from footy.pack import with_full_names
from footy.people import short_names
from footy.preview import match_id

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
BOLD = r"Leave only two or three back|Step up and squeeze|Win it back within a few seconds|Play at a high tempo|bold with the ball|Take a few more risks|Trust the attack|Commit one more player|Start fast|Win the first ten minutes|Go early and go often|Go for the early goal|hold a high line|everyone moves up ten metres|on the halfway line|Fill the box|Don't let .{1,30} out\."
TIMID = r"Get eight players behind the ball|Defend in two tight lines|Play the first twenty minutes safely|Nothing clever in the opening spell|Pack the space around"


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


PUSH_ON = r"[Gg]o for the second goal|Put fresh legs|Keep attacking and stay up|as if it were still level|where they are, up the pitch"


def words_and_board(team):
    """When ahead, the words may not send men forward while the board keeps them deep."""
    return [f"{team['name']}, {entry['phase']}: the board stands at {entry['board']['line']}, but {entry['do']!r}"
            for entry in team["tactics"]["instructions"]
            if entry["phase"] == "If ahead" and entry["board"]["line"] < 32 and re.search(PUSH_ON, entry["do"])]


PHASE_OF = {"first_half_for": "First half", "second_half_for": "After half-time", "second_half_against": "After half-time",
            "corners_for": "Corners", "corners_against": "Corners"}
WAITS = {  # words that leave the strength unused in its own phase
    "first_half_for": r"safely|Nothing clever|more careful of|Weather the start|Take the speed out|dull",
    "second_half_for": r"back from then on|deeper line|Slow the game down|Take fewer risks|defensive legs|tight shape|back from the hour",
    "corners_for": r"^(Clear it|Spend time on defending|Everyone back|Bring all eleven|Practise the second ball|Pick the markers|Don't let one|Settle it)",
}


def unused_strengths(team):
    """What the plan builds on has to come back in the instruction for that phase, in the reason and in what to do."""
    found, cards = [], {entry["phase"]: entry for entry in team["tactics"]["instructions"]}
    taken = {}
    for point in team["plan"]:
        if point["basis"] not in ("our strength", "our best measure"):
            continue
        key = point["measures"][0]
        phase = PHASE_OF.get(key, "With the ball" if key.endswith("_for") else "Without the ball")
        if taken.setdefault(phase, key) != key or {"Corners", "First half"} <= {phase, *taken}:
            continue  # a phase has room for one number, and the card for one of these two phases
        entry = cards.get(phase)
        if not entry or key not in entry["measures"]:
            found.append(f"{team['name']}: the plan builds on {key}, but {phase!r} doesn't use it")
        elif key in WAITS and re.search(WAITS[key], entry["do"]):
            found.append(f"{team['name']}: the plan builds on {key}, but {phase!r} says {entry['do']!r}")
        elif key == "corners_for" and entry["board"]["forward"] < 5:
            found.append(f"{team['name']}: the plan builds on corners, but the board keeps everyone back")
    return found


PLURAL = "wait|stay|deal|step|close(?! to| enough| behind)|attack|head|go|drop|block|take|are|hold|follow|carry|start|get|need|have"
JOB = "central midfielder|centre-back|striker|full-back|wing-back"


def bad_grammar(text, names):
    """One man with a plural verb, or two with a singular one."""
    name = rf"(?:{'|'.join(map(re.escape, sorted(names, key=len, reverse=True)))})(?: \([^)]*\))?"
    one = re.compile(rf"(?<!have )(?<!let )(?<!Have )(?<!Let )(?<!make )\b(?:{JOB}) {name} (?:{PLURAL})\b", re.I)
    several = re.compile(rf"(?<!one of )(?<!One of )\b{name} and {name} (?:never |always )?(?:waits|gets|needs|stays|is|goes|has|takes|holds)\b")
    return [match.group() for pattern in (one, several) if (match := pattern.search(text))]


# Said about the time of goals, which doesn't repeat, or about what a team wants, which no file shows.
NOT_KNOWN = r"by waiting|Waiting (for it to turn|has not)|gets its way|out of habit|usual caution has|like to test|do their scoring|Watch the clock|goals in the last \d+ .{1,40} came after half-time"


# ---------------------------------------------------------------- Both teams, and something to build on

MAIN = {"Without the ball", "With the ball", "Corners", "After half-time"}
OWN = {"our strength", "our best measure", "our results"}
RANK = re.compile(r"\((\d+)\w\w of (\d+)")


def balance(plan):
    """Every main reason needs a fact about each team, and every team a point about itself that is called what it is."""
    found = []
    for team, other in zip(plan["teams"], plan["teams"][::-1]):
        for entry in team["tactics"]["instructions"]:
            if entry["phase"] in MAIN and not (team["name"] in entry["because"] and other["name"] in entry["because"]):
                found.append(f"{team['name']}, {entry['phase']}: only one team in {entry['because']!r}")
        found += words_and_board(team) + unused_strengths(team)
        if claim := re.search(NOT_KNOWN, texts(team)):
            found.append(f"{team['name']}: {claim.group()!r} is nothing the data supports")
        own = [point for point in team["plan"] if point["basis"] in OWN]
        if not own:
            found.append(f"{team['name']}: nothing to build on")
        for point in own:
            if point["basis"] == "our results":
                found += results(team, point)
                continue
            rank, of = map(int, RANK.search(point["evidence"]).groups())
            strong = rank <= of / 3
            if strong != (point["basis"] == "our strength"):
                found.append(f"{team['name']}: {point['basis']}, but the rank is {rank} of {of}")
            if not strong and ("average" if rank <= 2 * of / 3 else "low") not in point["text"]:
                found.append(f"{team['name']}: {rank} of {of} is not called average or low in {point['text']!r}")
    return found


def results(team, point):
    """The matches in a point about results: real scores, a warning if they are few."""
    found = []
    real = {(row["opponent"], int(row["date"][8:]), f"{row['goals_for']}-{row['goals_against']}") for row in team["last_matches"]}
    latest, days = team["last_matches"][-1]["date"], {(row["opponent"], int(row["date"][8:])) for row in team["last_matches"]}
    for score, opponent, day in re.findall(r"(\d+-\d+) (?:at home to|at) (.+?) on (\d+) \w+", point["evidence"]):
        if (opponent, int(day)) in days and (opponent, int(day), score) not in real:
            found.append(f"{team['name']}: {score} against {opponent} is not in the last matches (from {latest})")
    if point["sample"] < 5 and "weak evidence" not in point["text"]:
        found.append(f"{team['name']}: {point['sample']} matches are not called weak evidence")
    return found


# ---------------------------------------------------------------- Players

PLACES = {"centre-back": lambda player, last, ends: player["line"] == 2, "striker": lambda player, last, ends: player["line"] == last,
          "central midfielder": lambda player, last, ends: player["position"] == "M" and not ends,
          "full-back": lambda player, last, ends: player["line"] == 2 and ends, "wing-back": lambda player, last, ends: ends}


def named_wrongly(team, eleven):
    """Names in the instructions: only for the place the player holds, and a doubt is called a doubt."""
    found, players = [], eleven["players"]
    short, last = short_names(players), max(player["line"] for player in players)
    for entry in team["tactics"]["instructions"]:
        found += [f"grammar: {bad!r}" for bad in bad_grammar(entry["do"], short.values())]
        for player in players:
            name, slots = short[player["name"]], [other["slot"] for other in players if other["line"] == player["line"]]
            for match in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)( \(a doubt| \(if he starts)?", entry["do"]):
                expected = " (a doubt" if player.get("doubt") else " (if he starts" if player["starts"] * 2 < player["of"] else None
                if match[1] != expected:
                    found.append(f"{name}: {match[1]} instead of {expected} in {entry['do']!r}")
                word = re.search(r"(centre-back|striker|central midfielder|full-back|wing-back)s? $", entry["do"][:match.start()])
                if word and not PLACES[word[1]](player, last, player["slot"] in (min(slots), max(slots)) and len(slots) >= 4):
                    found.append(f"{name} is no {word[1]}: {entry['do']!r}")
    return found


# ---------------------------------------------------------------- Repetition

SAME, SAME_BUT_NAMES = 5, 8   # plans that may share a sentence, and one that differs only in its names


def repetition(plans, lineups):
    """Sentences that too many of the page's team plans share."""
    exact, blank = Counter(), Counter()
    for plan in plans:
        players = [player for team in lineups.get(plan["id"], {}).values() for player in team["players"]]
        words = {team["name"] for team in plan["teams"]} | {player["name"] for player in players} | set(short_names(players).values())
        names = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, sorted(words, key=len, reverse=True))) + r")('s?)?(?!\w)")
        for team in plan["teams"]:
            card = team["tactics"]
            said = [card["approach"]["text"], *(point["text"] for point in team["plan"]),
                    *(entry[field] for entry in card["instructions"] for field in ("do", "because"))]
            sentences = {sentence for text in said for sentence in re.split(r"(?<=[.?!])\s+", text)}
            exact.update(sentences)
            blank.update({names.sub("_", sentence) for sentence in sentences})
    return [f"in {count} plans: {text!r}" for counts, limit in ((exact, SAME), (blank, SAME_BUT_NAMES))
            for text, count in counts.items() if count > limit]


LOW, HIGH = 1.1, 1.6   # forecast goals that speak against a good attack, and against a good defence


def false_doubts(plan, goals):
    """Places where the forecast is said to doubt a number that it doesn't. goals: the forecast, {"home": 1.5, "away": 1.2}."""
    found, goals = [], {side: round(value, 1) for side, value in goals.items()}
    for team, other in zip(plan["teams"], plan["teams"][::-1]):
        against = {"for": goals[team["side"]] <= LOW, "against": goals[other["side"]] >= HIGH}
        said = [(point["measures"][0], point["text"]) for point in team["plan"] if "The forecast doubts" in point["text"]]
        said += [("for" if words == "gives them only" else "against", entry["because"]) for entry in team["tactics"]["instructions"]
                 for words in re.findall(r"but the forecast (gives them only|has them conceding)", entry["because"])]
        found += [f"{team['name']}: the forecast is {goals}, no reason to doubt in {text!r}" for key, text in said
                  if not against[key.split("_")[-1]]]
    for team, other in zip(plan["teams"], plan["teams"][::-1]):
        against = {"for": goals[team["side"]] <= LOW, "against": goals[other["side"]] >= HIGH}
        doubted = {entry["measures"][0] for entry in team["tactics"]["instructions"] if entry["measures"] and "but the forecast" in entry["because"]}
        for point in team["plan"]:
            if point["basis"] == "our results":
                said = IN_WINS.search(point["text"])
                if said and re.search(HOPEFUL, point["text"]) and against["against" if said[1] in ("allowed", "conceded") else "for"]:
                    found.append(f"{team['name']}: the forecast is {goals}, no reason for hope in {point['text']!r}")
            elif point["measures"] and point["measures"][0] in doubted and "forecast" not in point["text"]:
                found.append(f"{team['name']}: an instruction doubts what the plan builds on in {point['text']!r}")
    return found


IN_WINS = re.compile(r"they (created|allowed|took|had|won|conceded) (?:more|less|fewer) (?:xG|shots)")
HOPEFUL = r"that number is within reach here|the same is possible here|nothing in the numbers rules that out here"
HARDER = r"that will be harder here|don't count on the same here|getting there again will take more"
GOOD_TARGET = r"are the sort of side to use that against|Against .{1,30} it should count|It is worth trying on"


def out_of_reach(plan):
    """Whether a good number from the wins is called possible or harder has to follow from the opponent's number beside it."""
    found = []
    for team in plan["teams"]:
        for point in team["plan"]:
            said, hopeful = IN_WINS.search(point["text"]), re.search(HOPEFUL, point["text"])
            if said and (hopeful or re.search(HARDER, point["text"]) and "forecast" not in point["text"]):
                usual = float(re.search(r"(?:usual \(|average of )(\d+\.\d)", point["text"])[1])
                theirs = float(re.findall(r"\d+\.\d", point["text"])[-1])
                gap = usual - theirs if said[1] not in ("allowed", "conceded") else theirs - usual
                if hopeful and gap > 0.05 * usual + 0.1:  # both numbers are rounded
                    found.append(f"{team['name']}: {theirs} against {usual} is no reason for hope in {point['text']!r}")
                elif not hopeful and gap < 0:
                    found.append(f"{team['name']}: {theirs} against {usual} is no reason to expect less in {point['text']!r}")
    return found


def wrong_targets(plan):
    """An opponent is a good side to use a strength against only if it is in the lower half for the number that meets it."""
    found = []
    for team in plan["teams"]:
        for point in team["plan"]:
            if re.search(GOOD_TARGET, point["text"]):
                rank, of = map(int, RANK.findall(point["evidence"])[-1])
                if rank <= of / 2:
                    found.append(f"{team['name']}: the opponent is {rank} of {of}, no good target in {point['text']!r}")
    return found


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
    lineups = Path(lineups) if lineups else Path(plans).with_name("lineups.json")
    elevens = {}
    if lineups.exists():
        elevens = {entry["id"]: {team["side"]: team for team in entry["teams"]} for entry in json.loads(lineups.read_text())["lineups"]}
    forecasts, goals = Path(plans).with_name("predictions.json"), {}
    if forecasts.exists():
        goals = {match_id(league["code"], match): match["expected_goals"]
                 for league in json.loads(forecasts.read_text())["leagues"] for match in league["fixtures"]}
    plans = json.loads(Path(plans).read_text())["plans"]
    problems = 0
    seen_questions = {}
    for plan in plans:
        found = contradictions(plan) + against_the_forecast(plan) + question_problems(plan) + balance(plan) + wrong_targets(plan) + out_of_reach(plan)
        if plan["id"] in goals:
            found += false_doubts(plan, goals[plan["id"]])
        question = plan.get("question")
        if isinstance(question, str) and question.strip():
            full = with_full_names(question)
            if full in seen_questions:
                found.append(f"duplicate question {full!r} (same as {seen_questions[full]})")
            else:
                seen_questions[full] = plan["id"]
        for team in plan["teams"]:
            if not any(len(point["measures"]) == 2 for point in team["plan"]):
                found.append(f"{team['name']}: no point meets a number of the opponent")
            eleven = elevens.get(plan["id"], {}).get(team["side"])
            if eleven:
                found += misfits(team, eleven["formation"]) + named_wrongly(team, eleven)
        for problem in found:
            problems += 1
            print(f"{plan['id']}: {problem}")
    for problem in repetition(plans, elevens):
        problems += 1
        print(problem)
    print(f"{len(plans)} matches, {problems} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
