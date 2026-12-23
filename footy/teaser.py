"""Two or three sentences per match for the front page.

A teaser has three parts: something that has gone wrong lately for one side, what
the other side can do about it, and what stays open. Many versions are possible
for each match. We take the most striking one whose parts are not already used
by many other matches on the page.
"""
from itertools import product
from zlib import crc32

from footy.approach import CLOSE_GAME, FAVOURITE, LEVEL, STARTS_FAST, WAITING, gap, loses_leads, some, total_goals
from footy.postmortem import RECENT, count_goals, day, has, result
from footy.ratings import name_league_once

SHORTEST, LONGEST = 220, 340
LATELY = 6   # a single match is only news if it is one of the latest six


def score(row):
    return f"{row['goals_for']:.0f}-{row['goals_against']:.0f}"


def place(row):
    return f"{'at home to' if row['venue'] == 'H' else 'away to'} {row['opponent']} on {day(row['date'])}"


def run_length(rows, happened):
    """How many of the latest matches in a row did this happen in?"""
    count = 0
    for row in reversed(rows):
        if not happened(row):
            break
        count += 1
    return count


def stories(us):
    """(kind, theme, how striking it is, sentence) for what has gone wrong lately. The theme links it to the answer."""
    recent, rows, name = us.recent, us.team["rows"][-RECENT:], us.name
    halves, latest = [row for row in rows if has(row, "half_for", "half_against")], rows[-LATELY:]
    lost = [row for row in latest if row in halves and row["half_for"] - row["half_against"] >= 2 and result(row) != "W"]
    if lost:
        row = lost[-1]
        end = "drew" if result(row) == "D" else "lost"
        yield "big lead lost", "late", 5, f"{name} were {row['half_for']:.0f}-{row['half_against']:.0f} up at half-time {place(row)} and {end} {score(row)}."
    if loses_leads(recent):
        yield "leads", "late", 3, f"{name} led at half-time in {recent.led} of their {us.span} and failed to win {some(recent.slipped, recent.led)}."
    twice = sum(row["goals_against"] - row["half_against"] >= 2 for row in halves)
    if twice >= 4:
        yield "second halves", "late", twice / 2, f"{name} have conceded at least twice after half-time in {twice} of their {us.span}."
    if recent.behind >= 4:
        yield "slow starts", "early", recent.behind / 2, f"{name} have gone in behind at half-time in {recent.behind} of their {us.span}."
    beaten = [row for row in latest if row["goals_against"] - row["goals_for"] >= 4]
    if beaten:
        yield "heavy defeat", "defence", 4, f"{name} lost {score(beaten[-1])} {place(beaten[-1])}."
    if recent.open >= 5:
        yield "open defence", "defence", recent.open / 2, f"{name} have given up far more chances than an average side in {recent.open} of their {us.span}."
    if recent.blanks >= 4:
        yield "blanks", "scoring", recent.blanks / 2, f"{name} have failed to score in {recent.blanks} of their {us.span}."
    wasted = [row for row in latest if has(row, "xg_for") and row["xg_for"] - row["goals_for"] >= 1.5 and result(row) != "W"]
    if wasted:
        row = max(wasted, key=lambda row: row["xg_for"] - row["goals_for"])
        end = f"scored only {count_goals(row['goals_for']).split()[0]}, and didn't win" if row["goals_for"] else "didn't score"
        yield "one that got away", "finishing", 3.5, f"{name} had chances worth {row['xg_for']:.1f} goals {place(row)} but {end}."
    if recent.unrewarded >= 3:
        yield "better side", "finishing", recent.unrewarded / 1.5, (f"{name} have been clearly the better side in {recent.unrewarded} of their "
                                                                   f"{us.span} without winning any of the {recent.unrewarded}.")
    winless = run_length(rows, lambda row: result(row) != "W")
    if winless >= 4:
        matches = f"any of their {us.span}" if winless == len(rows) else f"in {winless} {us.team['history']} matches"
        yield "winless", "run", winless / 2, f"{name} have not won {matches}."
    defeats = [row for row in rows if result(row) == "L"]
    if defeats:
        yield "last defeat", "little", -3, f"{name} last lost a {us.team['history']} match {place(defeats[-1])}, going down {score(defeats[-1])}."
    else:
        yield "unbeaten", "little", -4, f"Not much has gone wrong for {name}, who are unbeaten in their {us.span}."


def answers(theme, us, them):
    """What we can do about it. us is the side without the problem in the story."""
    name, other = us.name, them.name
    careful, fast, tight = us.approach in WAITING, us.approach in STARTS_FAST, total_goals(us, them) < CLOSE_GAME
    if theme == "late":
        if us.is_("second_half_for", "strong"):
            yield f"{us.fact('second_half_for')}, so reaching half-time level would suit them."
        yield f"That is a reason for {name} to keep an attacking change for the last half-hour, whatever the score."
        yield f"If it is level with half an hour to go, {name} have good reason to be the braver side."
        yield f"{name} should plan for a long match and hold back one fresh forward for the end of it."
        if us.win - them.win < FAVOURITE:
            yield f"So {name} need not panic if they fall behind: staying within a goal until the hour keeps them in it."
    elif theme == "early":
        if us.is_("first_half_for", "strong"):
            yield f"{us.fact('first_half_for')}, so a fast start is the obvious plan."
        if fast:
            yield f"The invitation for {name} is to attack from kick-off and make {other} chase the match again."
            yield f"{name} look better off going for it early than waiting to see what happens."
        if careful:
            yield f"{name} don't have to rush at them: a level half-time would already be more than {other} are used to."
        yield f"An early goal for {name} would put {other} in exactly the spot they have struggled with."
    elif theme == "defence":
        if us.attack == "strong":
            yield f"{us.fact(us.attack_key)}, and can make that hurt."
        if us.attack == "weak":
            yield f"{name} have found it hard to score or create, but they may not get a better invitation than this."
        yield f"{name} should get openings, and the job is to take one while the match is still level."
        if not careful:
            yield f"It gives {name} good reason to be bold with the ball and to keep going for another goal if they score."
        if careful:
            yield f"{name} may not attack often, so the openings that do come have to count."
        else:
            yield f"For {name} that is a case for committing an extra player to each attack."
    elif theme == "scoring":
        if us.defence == "strong" and tight:
            yield f"{us.fact(us.defence_key)}, so one goal of their own might settle it."
        if not fast:
            yield f"{name} can afford some patience: keep it tight, and the pressure moves to {other}."
        if tight:
            yield f"That changes the sums for {name}: one goal and a well-organised hour could be enough."
        yield f"If {name} score first, {other} have to find something that has been missing."
    elif theme == "finishing":
        if us.defence == "strong":
            yield f"This time they meet a side that gives little away: {us.fact(us.defence_key)}."
        yield f"{name} can't count on being let off too, so keeping {other} out of the box comes first."
        if careful:
            yield f"Chances like that don't go to waste for ever, so {name} would do well to protect the middle and allow only awkward shots."
        if not careful:
            yield f"The best answer for {name} is to keep the ball at the other end and give {other} fewer tries."
    elif theme == "little":
        yield f"{name} have to make the first hour awkward: stay close, stay patient, and see if any nerves appear."
        yield f"It will take discipline and one well-taken chance, and {name} have to be ready when it comes."
    else:
        if fast:
            yield f"Results like that wear on a team, so {name} should make the opening half-hour as uncomfortable as they can."
            yield f"{name} can use the doubt: start well, score first, and see how {other} respond."
        else:
            yield f"For {name} the job is to keep it level for as long as possible and let the doubt grow."
            yield f"{name} need not force anything: the longer this stays close, the heavier that run may feel."


QUESTIONS = {  # by story, so that the question is about the same thing as the fact
    "big lead lost": ["Is any lead safe with {them}?", "Can {them} see a match out this time?"],
    "leads": ["Can {them} see a match out this time?", "Is a half-time lead worth much here?"],
    "second halves": ["Can {them} hold firm after the break this time?", "What will {them} have left after half-time?"],
    "slow starts": ["Can {them} reach half-time level for once?", "What happens if {them} score first instead?"],
    "heavy defeat": ["How do {them} respond to a defeat like that?", "Was that one bad day for {them}, or a warning?"],
    "open defence": ["Can {them} close the door in time?", "How many chances will {them} give away this time?"],
    "blanks": ["Where will {whose} first goal come from?", "Can {them} find a goal from somewhere?"],
    "one that got away": ["Will {them} take their chances this time?", "Can {them} afford another day like that?"],
    "better side": ["When will {whose} results catch up?", "How long can {them} go on playing well for nothing?"],
    "winless": ["Is this where {them} stop the run?", "Do {them} have an answer ready?"],
    "last defeat": ["What would it take to upset {them}?", "Can anyone knock {them} out of their stride?"],
    "unbeaten": ["What would it take to upset {them}?", "Can anyone knock {them} out of their stride?"],
}


def endings(theme, us, them, forecast):
    """What stays open, as statements."""
    fixable = theme in ("late", "early", "defence", "scoring")  # a habit, not a run of results
    best, worst = (us, them) if us.win >= them.win else (them, us)
    likely = forecast["likely_score"]
    if best.win - worst.win < FAVOURITE and gap(us, them) > LEVEL:
        yield f"The forecast leans slightly to {best.name}, {best.percent} to {worst.percent}, so one good idea could decide it."
    elif gap(us, them) <= LEVEL:
        yield f"The forecast can hardly separate them, {best.percent} to {worst.percent}, so one good idea could decide it."
    elif best is them:
        if fixable:
            yield f"{them.name} are still favourites at {them.percent}, and the open question is how much this weakness matters."
            yield f"The forecast still has {them.name} ahead, {them.percent} to {us.percent}, but it can't tell whether they have fixed this."
        yield f"{them.name} are still the likelier winners at {them.percent}, but that leaves {100 - int(them.percent[:-1])}% for something else."
    else:
        yield f"{us.name} are favourites at {us.percent}, which still leaves plenty of ways for this to go wrong."
        if fixable:
            yield f"The forecast gives {them.name} {them.percent}, and fixing this is where a better chance would start."
    if abs(likely["home"] - likely["away"]) <= 1:
        yield f"Our likely score is {likely['home']}-{likely['away']}, close enough for one change from the bench to matter."
    if theme == "late":
        yield "The last half-hour may say more about this match than the first hour."
    if theme == "early":
        yield f"Much depends on what {them.name} change in the opening half-hour."
    if theme == "scoring":
        yield f"What stays open is whether {them.name} change the attack or trust it once more."
    if theme == "finishing":
        yield f"Nobody can say when {whose_luck(them)} will turn, only that the chances have been there."


def whose_luck(them):
    return f"{them.whose} luck"


def versions(sides, forecast):
    """(how striking, parts used, text) for every way to tell this match."""
    for us, them in (sides, sides[::-1]):
        for kind, theme, striking, story in stories(them):
            if theme == "little" and them.win < us.win:
                continue  # only a favourite can be praised for having few problems
            questions = [question.format(them=them.name, whose=them.whose) for question in QUESTIONS[kind]]
            statements = list(endings(theme, us, them, forecast))
            for (number, answer), (last, ending) in product(enumerate(answers(theme, us, them)), enumerate(statements + questions)):
                asks = last >= len(statements)
                orders = {"story first": [story, answer, ending]}
                if asks:
                    orders["question first"] = [ending, story, answer]
                for order, parts in orders.items():
                    text = name_league_once(" ".join(parts), us.league, them.league)
                    used = [("sentence", story), ("kind", kind), ("answer", theme, number, answer.startswith(us.name)),
                            ("ending", kind if asks else "", last if asks else ending.split(us.name)[0].split(them.name)[0][:20]),
                            ("question" if asks else "statement",)]
                    yield striking, used, text


# How much it counts against a version that one of its parts was used before.
REPEAT_COST = {"sentence": 4, "kind": 0.25, "answer": 0.6, "ending": 0.35, "question": 0.16, "statement": 0.08}


def write_teaser(home, away, forecast, used):
    """The teaser for one match. home and away are Sides; used counts the parts of earlier teasers."""
    fitting = [version for version in versions((home, away), forecast) if SHORTEST <= len(version[2]) <= LONGEST]
    if not fitting:
        return None

    def cost(version):
        striking, parts, text = version
        repeats = sum(REPEAT_COST[part[0]] * used[part] for part in parts)
        return repeats - striking, crc32(text.encode())

    _, parts, text = min(fitting, key=cost)
    used.update(parts)
    return text
