"""The tactics card: one approach for the match, then what to do in each phase.

"do" is football judgement: what a coach might ask for, given the numbers.
"because" and "evidence" are facts from the results files. Nothing here says a
team already presses, crosses or plays long, because the files cannot show it.

This file chooses the approach and puts the card together. The rules for each
phase are in phases.py and scoreline.py, the facts behind them in reasons.py, a
team's best numbers in assets.py and the players' places in people.py.
"""
from collections import Counter

from footy.assets import DOING, find_asset
from footy.phases import OPEN_PLAY, PHASES, STARTS_FAST, corners, without_the_ball  # noqa: F401
from footy.ratings import in_league, whole_percents
from footy.reasons import upper
from footy.scoreline import loses_leads, some  # noqa: F401
from footy.side import (CLOSE_GAME, FAVOURITE, LEVEL, OFTEN, OPEN_GAME, Side, corner_chance, gap, situation, stronger_late,  # noqa: F401
                        total_goals)


# ---------------------------------------------------------------- The approach

def choose_approach(us, them):
    """The name of the approach. The forecast decides who has to take risks; the ratings decide where."""
    state = situation(us, them)
    if state == "underdog":
        if us.attack == "strong" or (us.attack != "weak" and them.defence == "weak"):
            return "Take the game to them in bursts"
        if stronger_late(us, them):
            return "Stay in it, then go late"
        if us.defence == "strong":
            return "Stand firm and pick your moments"
        if corner_chance(us, them):
            return "Keep it close and use the corners"
        return "Protect the box first" if us.defence == "weak" and them.attack != "weak" else "Stay compact and break"
    if state == "favourite":
        if them.defence == "strong":
            return "Patient pressure"
        if us.defence == "weak" or them.attack == "strong":
            return "Attack with cover behind"
        if them.attack == "weak":
            return "Pin them back"
        if stronger_late(us, them):
            return "Wear them down"
        return "Win the patient game" if us.attack == "weak" and total_goals(us, them) < CLOSE_GAME else "Take charge early"
    if us.defence == "weak" and them.defence == "weak" and total_goals(us, them) >= CLOSE_GAME:
        return "Outscore them"
    if us.defence == "weak" and them.attack != "weak":
        return "Attack with cover behind" if us.attack == "strong" else "Protect the box first"
    if them.defence == "weak":
        return "Go at their defence"
    if us.attack == "weak" and them.attack != "strong" and total_goals(us, them) < CLOSE_GAME:
        return "Win the patient game"
    if stronger_late(us, them):
        return "Stay level, then push"
    if us.defence == "strong" and us.attack != "strong":
        return "Stand firm and pick your moments"
    if them.defence == "strong" and total_goals(us, them) < CLOSE_GAME:
        return "Win the patient game"
    if us.attack == "strong":
        return "Take charge early"
    return "Attack with cover behind" if total_goals(us, them) >= OPEN_GAME else "Stay compact and break"


# name -> (ways to explain it, which numbers it rests on: ours, theirs)
APPROACHES = {
    "Take the game to them in bursts": ([
        "Sitting back for ninety minutes would waste {our} attack. Pick spells to go forward in numbers, then get everyone back behind the ball.",
        "{us} are less likely to win but have enough going forward to hurt {them}. Attack in short, committed spells instead of chasing the whole match."],
        "attack", "defence"),
    "Stay in it, then go late": ([
        "The first aim is to reach half-time level or one behind. The second half is where {us} have their best chance, so save legs and ideas for it.",
        "Nothing has to be won early. Keep the score small and make the last half-hour the time to take risks."],
        "second_half_for", "second_half_against"),
    "Stand firm and pick your moments": ([
        "{our} defence can carry this one, so let the match be about it. A low score suits them.",
        "Make {them} work through a settled defence and wait. {us} don't need many attacks if they give little away."],
        "defence", "attack"),
    "Keep it close and use the corners": ([
        "Open play may not give {us} much, so make dead balls count. Stay close on the score and treat each corner as a real chance.",
        "Defend first, and when {us} do get forward, make sure it ends in a shot or a corner."],
        "corners_for", "corners_against"),
    "Protect the box first": ([
        "{us} can't afford an open match. Give {them} the space far from goal, guard the area in front of it, and attack only with cover in place.",
        "Start from the back: fewer bodies forward, more in front of goal, and no hurry to make the match exciting.",
        "What {us} must avoid is conceding first and having to chase. They should fill the space in front of goal and make {them} earn every yard.",
        "Make this a match about {our} box. If {them} are kept out of it for an hour, the pressure moves to them.",
        "Keep it small. {us} give away the middle of the pitch, never the middle of the box, and let {them} grow impatient."],
        "defence", "attack"),
    "Stay compact and break": ([
        "Keep the team short from front to back, let {them} have the ball in harmless areas, and go quickly when it is won.",
        "A slow, crowded match helps {us}. Stay close together and look for the first quick pass forward after winning it.",
        "Let {them} do the running with the ball. {us} stay close together and choose the two or three moments to break out.",
        "Give {them} a crowd to play through. When the ball turns over, the first thought is forward."],
        "attack", "attack"),
    "Patient pressure": ([
        "{us} should have the better of this, but {them} don't open up easily. Keep the ball moving and don't start forcing it if it is 0-0 after an hour.",
        "Expect to wait for this one. Steady pressure, few cheap losses of the ball, and trust that chances will come."],
        "attack", "defence"),
    "Attack with cover behind": ([
        "{us} should go for it, but not with everyone. Keep enough players behind the ball that one mistake doesn't undo the good work.",
        "The match is there to be won, and the risk is at the other end. Attack with five or six and leave the rest in position.",
        "Two jobs at once: make the most of the ball, and never leave {them} an open pitch to run into."],
        "defence", "attack"),
    "Pin them back": ([
        "{them} offer little going forward, so play the match in their half, win the ball back early and start again.",
        "Squeeze {them} in. With {their} attack this quiet, {us} can hold a high line and keep the pressure on.",
        "The aim is to live in the other half. The more of this match is played near {their} goal, the less can go wrong at the other end.",
        "{us} can afford to be brave here. Keep numbers up the pitch and give {them} no rest between attacks.",
        "Don't let {them} out. Lose the ball high, win it high, and make their clearances come straight back.",
        "The danger for {us} is a slow, tidy match. Keep the pressure up and ask {them} to defend for ninety minutes."],
        "attack", "attack"),
    "Wear them down": ([
        "Make {them} run in the first half and expect the reward in the second. Keep the tempo up even if it is level at the break.",
        "The longer it goes on, the better it should get for {us}. Keep asking questions and don't rush the first hour."],
        "second_half_for", "second_half_against"),
    "Take charge early": ([
        "{us} should set the terms from the start: go forward with purpose and make {them} chase the match.",
        "There is no reason to wait and see. Start quickly, get the first goal, then choose the pace.",
        "{us} have enough to win this, so act like it: take the ball, take the initiative, and don't let {them} feel comfortable.",
        "The first half-hour is the time to make the difference felt. Keep it simple, keep it quick, and get shots in the box."],
        "attack", "defence"),
    "Outscore them": ([
        "Neither defence has earned much trust, so a cautious plan could fail anyway. Put the effort into making more chances than {them}.",
        "This one could be open whatever {us} intend. Go for goals, but keep two players back at every attack."],
        "defence", "defence"),
    "Go at their defence": ([
        "The gap between these sides is small, and {their} defence is the place to widen it. Run at it, and keep running at it.",
        "Make {them} defend. In an even match, putting the weaker part of their team to work is the best use of the ball."],
        "attack", "defence"),
    "Stay level, then push": ([
        "Keep the first half quiet and the score level. The time to raise the risk is after the break.",
        "There's little between the sides, so choose when to take risks: later rather than sooner."],
        "second_half_for", "second_half_against"),
    "Win the patient game": ([
        "Chances should be few, so the side that stays calm longest may get the best one. Don't give {them} a cheap goal.",
        "Think of it as a match decided by one goal. Keep the shape and wait for a clear opening."],
        "defence", "defence"),
}
WAITING = {"Stay in it, then go late", "Stand firm and pick your moments", "Keep it close and use the corners", "Protect the box first",
           "Stay compact and break", "Stay level, then push", "Win the patient game"}


def twists(us, them):
    """Sentences that are only true of this match-up. One of them goes into the approach."""
    ours, theirs, total = us.recent, them.recent, total_goals(us, them)
    if loses_leads(ours):
        yield f"{us.name} have led at half-time {ours.led} times lately and not won {some(ours.slipped, ours.led)}, so don't plan to sit on a lead."
    if ours.blanks >= OFTEN:
        yield f"{us.name} failed to score in {ours.blanks} of the {us.span}, so a first goal would change the feel of this one."
    if theirs.blanks >= OFTEN and them.goals == "few":
        yield f"{them.name} failed to score in {theirs.blanks} of their {them.span}, so a clean sheet is a fair target."
    if theirs.open >= 5 and us.goals != "few":
        yield f"Chances should come at some point: {them.name} gave up plenty in {theirs.open} of their {them.span}."
    if ours.open >= 5:
        yield f"{us.name} gave up plenty of chances in {ours.open} of the {us.span}, and another match like that would undo any plan."
    if theirs.shut_out >= OFTEN and total < CLOSE_GAME:
        yield f"{them.name} have kept {theirs.shut_out} clean sheets in their {them.span}, so one goal could be worth a lot."
    if theirs.unrewarded >= 3:
        yield (f"Don't be fooled by {them.whose} results: they were the better side without winning in {theirs.unrewarded} "
               f"of their {them.span}.")
    if ours.unrewarded >= 3:
        yield f"{us.name} were clearly on top without winning in {ours.unrewarded} of the {us.span}, so there is no need to tear anything up."
    if theirs.after_for >= 2 * max(theirs.before_for, 1):
        yield (f"Watch the clock: {theirs.after_for} of {them.whose} {theirs.after_for + theirs.before_for} goals in their {them.span} "
               "came after half-time.")
    if ours.after_against >= 2 * max(ours.before_against, 1):
        yield (f"{ours.after_against} of the {ours.after_against + ours.before_against} goals {us.name} let in over the {us.span} "
               "came after half-time, so keep fresh legs for it.")
    if us.win < them.win:
        return  # what follows is about the match, so one side saying it is enough
    if total <= 2.3:
        yield f"The forecast adds up to only {total:.1f} goals, so the first one matters even more than usual."
    elif total >= OPEN_GAME:
        yield f"The forecast adds up to {total:.1f} goals, so one goal is unlikely to be the end of it."


def starting_point(us):
    """What the plan of a side that isn't the favourite is built on, in ways that never call a low rank a strength."""
    doing, league = DOING[us.asset.key], in_league(us.league)
    if us.asset.level == "strong":
        doubt = "" if us.agrees(us.asset.key) else ", even if the forecast expects less of it here"
        return [f"What {us.name} do well is {doing}, so the plan is built on that{doubt}.",
                f"Start from {doing}, where {us.name} are among the best third of {league}{doubt}.",
                f"{us.name} have something of their own to rely on: {doing}{doubt}.",
                f"The thing to protect is {us.whose} own strength, {doing}{doubt}.",
                f"Not everything has to be about the opponent: {us.name} are good at {doing}{doubt}."]
    if us.asset.level == "middling":
        return [f"{us.name} are not among the best at anything measured here, but {doing} is what they do best, so begin there.",
                f"{upper(doing)} is only average at {us.name}, but nothing they do ranks higher, so the plan starts with it.",
                f"The base is modest: {doing}, average for {league} and still the best {us.name} have."]
    return [f"The numbers offer {us.name} little to build on: even their best one, {doing}, is low for {league}.",
            f"There is no hidden strength at {us.name} to point to. Their best number, {doing}, is still a low one."]


def describe_approach(us, them, forecast, mixed):
    name, other, total = choose_approach(us, them), choose_approach(them, us), total_goals(us, them)
    ways, ours, theirs = APPROACHES[name]
    text = us.choose(ways, them, 'approach').format(us=us.name, them=them.name, our=us.whose, their=them.whose)
    special = list(twists(us, them))
    if us.asset and situation(us, them) == "underdog":
        text += f" {us.choose(starting_point(us), them, 'start')}"
    elif special:
        text += f" {us.choose(special, them, 'twist')}"
    if name in WAITING and other in WAITING:
        text += " " + us.choose([f"{them.name} have reasons to wait too, so the first goal may change both plans.",
                                 f"{them.name} may be just as careful, until somebody scores.",
                                 f"Expect {them.name} to be in no hurry either, at least at 0-0."]
                                if name != other or total >= CLOSE_GAME else
                                ["Both sides have the same reason to be careful, so expect a slow start.",
                                 f"{them.name} have the same reason to be careful, so expect a slow start."], them, "wait")
    elif name not in WAITING and other not in WAITING and total >= CLOSE_GAME:
        open_match = [f"{them.name} have reasons to attack as well, so the match could open up.",
                      f"With {them.name} likely to come forward too, this could open up.",
                      f"{them.name} are not expected to sit and wait either, so it could open up at both ends.",
                      f"Neither side has a reason to hide, so {them.name} could open up as well.",
                      f"Expect {them.name} to have a go too, which means the game could open up."]
        text += f" {us.choose(open_match, them, 'open')}"
    keys = {"attack": "attack_key", "defence": "defence_key"}
    pairs = [(side, getattr(side, keys[key]) if key in keys else key) for side, key in ((us, ours), (them, theirs))]
    parts = [side.show(key, mixed) for side, key in pairs if key in side.ratings]
    chances = f"Forecast: {us.name} win {us.percent}, draw {forecast['draw']}%, {them.name} win {them.percent}"
    return {"name": name, "text": text, "evidence": "; ".join([chances, *parts])}


# ---------------------------------------------------------------- The card

def draw_board(phase, shape, us, them):
    """The rule's shape, moved up a little for a favourite and back for an underdog.

    That keeps the two teams' boards consistent: the side with more of the game
    stands higher, the other lower.
    """
    shift = {"favourite": 4, "even": 0, "underdog": -4}[situation(us, them)] if phase in OPEN_PLAY else 0
    line = shape.line + shift
    return {"line": line, "length": min(shape.length, 95 - line), "width": shape.width, "forward": shape.forward}


# The same moment seen from both sides: (what one team is doing, what the other is).
# In the first two, the first team's board gives way to the second's.
SAME_MOMENT = [("With the ball", "Without the ball"), ("If behind", "If ahead"), ("After half-time", "After half-time"),
               ("First half", "First half")]
CLOSEST, FURTHEST = 75, 58   # the two back lines, added up: 75 leaves a quarter of the pitch between them


def fit_boards(cards):
    """Make the two teams' boards possible at the same time.

    One team's back line is the limit for the other's forwards (offside), and
    two high lines would leave no room for twenty players in between.
    """
    for ours, theirs in (("home", "away"), ("away", "home")):
        boards = {side: {entry["phase"]: entry["board"] for entry in cards[side]["instructions"]} for side in cards}
        for our_phase, their_phase in SAME_MOMENT:
            one, other = boards[ours].get(our_phase), boards[theirs].get(their_phase)
            if not one or not other:
                continue
            excess = one["line"] + other["line"] - CLOSEST
            if our_phase != their_phase:
                one["line"] = max(min(one["line"], CLOSEST - other["line"]), FURTHEST - other["line"])
            elif excess > 0:
                one["line"] -= (excess + 1) // 2
                other["line"] -= (excess + 1) // 2
            for board, facing in ((one, other), (other, one)):
                furthest = 102 - facing["line"]  # level with their back line, more or less
                board["length"] = max(20, min(board["length"], furthest - board["line"]))
                beyond_halfway = round(11 * (board["line"] + board["length"] - 50) / board["length"])
                board["forward"] = min(board["forward"], max(3, beyond_halfway))


def make_sides(home, away, forecast, lineups=None, used=None):
    """Both teams with their part of the forecast. home and away are teams as gameplan.py builds them.

    lineups: {"home": a team from lineups.json or only its formation, "away": ...}, where we have them.
    used: counts the wordings on the page so far, so that the plans don't all sound the same.
    """
    goals, chances, lineups = forecast["expected_goals"], forecast["probs"], lineups or {}
    first, _, last = whole_percents([chances[key] for key in ("home", "draw", "away")])
    sides = {"home": Side(home, chances["home"], goals["home"], goals["away"], first, lineups.get("home")),
             "away": Side(away, chances["away"], goals["away"], goals["home"], last, lineups.get("away"))}
    said, used = set(), Counter() if used is None else used
    for side, other in (("home", "away"), ("away", "home")):
        sides[side].used, sides[side].said = used, said
        sides[side].asset = find_asset(sides[side], sides[other])
    for side, other in (("home", "away"), ("away", "home")):
        sides[side].approach = choose_approach(sides[side], sides[other])
    return sides


def make_tactics(sides, forecast):
    """{"home": card, "away": card}, from make_sides."""
    mixed = sides["home"].league != sides["away"].league
    chances = forecast["probs"]
    percents = dict(zip(("home", "draw", "away"), whole_percents([chances[key] for key in ("home", "draw", "away")])))
    cards = {side: tactics_card(sides[side], sides[other], percents, mixed) for side, other in (("home", "away"), ("away", "home"))}
    fit_boards(cards)
    return cards


def show_support(support, mixed):
    """The numbers behind an instruction. support: words, or a list of words and (side, rating)."""
    if isinstance(support, str):
        return support
    return "; ".join(part if isinstance(part, str) else part[0].show(part[1], mixed) for part in support
                     if isinstance(part, str) or part[1] in part[0].ratings)


def tactics_card(us, them, probs, mixed):
    """One team's approach and instructions. careful: the approach is to wait, so no phase may say charge."""
    found, careful = [], choose_approach(us, them) in WAITING
    approach = describe_approach(us, them, probs, mixed)
    for phase, rule in PHASES:
        if phase == "First half" and found[-1]["phase"] == "Corners":
            continue
        answer = rule(us, them, careful)
        if not answer:
            continue
        ways, reasons, support, shape = answer
        # One count from recent matches is enough to make it a judgement: only ratings have passed the repeatability test.
        measured = not isinstance(support, str) and not any(isinstance(part, str) for part in support)
        found.append({
            "phase": phase, "do": us.choose(ways, them, phase), "because": us.choose(reasons, them, "because") if phase in ("If ahead", "If behind") else us.reason(reasons),
            "evidence": show_support(support, mixed), "kind": "measured" if measured else "judgement",
            "measures": [key for _, key in support] if measured else [], "board": draw_board(phase, shape, us, them)})
    return {"approach": approach, "instructions": found}
