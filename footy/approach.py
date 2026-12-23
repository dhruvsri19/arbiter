"""The tactics card: one approach for the match, then what to do in each phase.

"do" is football judgement: what a coach might ask for, given the numbers.
"because" and "evidence" are facts from the results files. Nothing here says a
team already presses, crosses or plays long, because the files cannot show it.

Each phase looks at its rules from top to bottom and takes the first that fits,
so the most telling fact has to stand first. docs/gameplan.md lists the inputs.
"""
from types import SimpleNamespace
from typing import NamedTuple

from footy.postmortem import A_LOT, CLEAR_GAP, FINISHING, RECENT, has, possessive, result, weak_evidence
from footy.ratings import can_drive, level, name_league_once, pick, quality, show, standing, whole_percents

FAVOURITE = 0.10     # this much more likely to win than the opponent: a favourite
LEVEL = 4            # percentage points between the two chances of winning, to call them equal
# Forecast goals for one team. Every sentence about how much a team will score
# uses these, so that the two sides of a match can't be told opposite things.
HARDLY_ANY, FEW_GOALS, USUAL, MANY_GOALS, PLENTY = 0.9, 1.1, 1.3, 1.6, 2.2
CLOSE_GAME, OPEN_GAME = 2.8, 3.2     # forecast goals for both together
OFTEN = 4            # times in the last ten, to call something frequent

# rating -> how to state it as a fact, and the short form for the evidence
FACTS = {
    "xg_for": "create {} xG", "xg_against": "allow {} xG", "goals_for": "score {} goals", "goals_against": "concede {} goals",
    "shots_for": "take {} shots", "shots_against": "allow {} shots", "corners_for": "win {} corners",
    "corners_against": "concede {} corners", "first_half_for": "score {} goals before half-time",
    "second_half_for": "score {} goals after half-time", "second_half_against": "concede {} goals after half-time",
}


# ---------------------------------------------------------------- What a team's last ten say

def summarise(rows, averages):
    """Counts from the last ten matches: leads, deficits, wasted chances, second halves."""
    recent = rows[-RECENT:]
    halves = [row for row in recent if has(row, "half_for", "half_against")]
    led = [row for row in halves if row["half_for"] > row["half_against"]]
    behind = [row for row in halves if row["half_for"] < row["half_against"]]
    chances = [row for row in recent if averages["xg"] and has(row, "xg_for", "xg_against", "shots_for")]
    good_days = [row for row in chances if row["xg_for"] >= averages["xg"]]
    return SimpleNamespace(
        played=len(recent), halves=len(halves),
        led=len(led), kept=sum(result(row) == "W" for row in led), slipped=sum(result(row) != "W" for row in led),
        behind=len(behind), rescued=sum(result(row) != "L" for row in behind), beaten=sum(result(row) == "L" for row in behind),
        blanks=sum(row["goals_for"] == 0 for row in recent), shut_out=sum(row["goals_against"] == 0 for row in recent),
        after_for=int(sum(row["goals_for"] - row["half_for"] for row in halves)),
        after_against=int(sum(row["goals_against"] - row["half_against"] for row in halves)),
        before_for=int(sum(row["half_for"] for row in halves)), before_against=int(sum(row["half_against"] for row in halves)),
        wasted=sum(row["xg_for"] - row["goals_for"] >= FINISHING for row in good_days),
        harmless=sum(row["shots_for"] >= averages["shots"] and row["xg_for"] < averages["xg"] for row in chances),
        open=sum(row["xg_against"] >= A_LOT * averages["xg"] for row in chances),
        unrewarded=sum(row["xg_for"] - row["xg_against"] >= CLEAR_GAP and result(row) != "W" for row in chances))


class Side:
    """One team as the rules below see it."""

    def __init__(self, team, chance_to_win, expected_goals, expected_against, percent=None, formation=None):
        self.name, self.whose = team["name"], possessive(team["name"])
        self.team, self.ratings, self.league = team, team["ratings"], team["competition"]
        self.win, self.percent = chance_to_win, f"{round(chance_to_win * 100) if percent is None else percent}%"
        # Rounded as shown, so that a sentence never disagrees with the number in it.
        self.expected, self.expected_against = round(expected_goals, 1), round(expected_against, 1)
        self.approach = None  # set once both teams are known
        rows = [int(part) for part in (formation or "").split("-") if part.isdigit()]
        self.back, self.front = (rows[0], rows[-1]) if len(rows) >= 3 else (None, None)
        self.recent = summarise(team["rows"], team["averages"])
        self.span = f"last {self.recent.played} {team['history']} matches"
        # Chances say more than goals, but the Champions League data has goals only.
        self.attack_key = "xg_for" if "xg_for" in self.ratings else "goals_for"
        self.defence_key = "xg_against" if "xg_against" in self.ratings else "goals_against"

    def choose(self, ways, them, *seed):
        """A wording that stays the same every day, and never the one the opponent gets from the same rule."""
        match = sorted((self.name, them.name))
        first = pick(range(len(ways)), *match, *seed)
        return ways[(first + match.index(self.name)) % len(ways)]

    def is_(self, key, *levels):
        return key in self.ratings and can_drive(key) and level(self.ratings[key]) in levels

    def rank(self, key):
        return quality(self.ratings[key]) if key in self.ratings else 0.5

    def fact(self, key):
        """"Leeds allow 1.1 xG a match, the best in the Premier League"."""
        if key == self.attack_key and self.attack != level(self.ratings[key]):
            return f"The forecast gives {self.name} {self.expected:.1f} goals"
        if key == self.defence_key and self.defence != level(self.ratings[key]):
            return f"The forecast has {self.name} conceding {self.expected_against:.1f} goals"
        rating = self.ratings[key]
        amount = f"{rating['exact']:.1f}"
        return f"{self.name} {FACTS[key].format(amount)} a match, {standing(rating, self.league)}"

    def show(self, key, mixed):
        text = show(self.team, FACTS[key], self.ratings[key], mixed)
        if key == self.attack_key and self.attack != level(self.ratings[key]):
            text += f", but the forecast gives them {self.expected:.1f}"
        if key == self.defence_key and self.defence != level(self.ratings[key]):
            text += f", but the forecast has them conceding {self.expected_against:.1f}"
        return text

    # A rank says how a team did against everyone; the forecast is about this
    # opponent. If they clearly disagree, the forecast has the last word.
    @property
    def attack(self):
        rank = level(self.ratings[self.attack_key])
        if self.expected <= HARDLY_ANY:
            return "weak"
        if self.expected >= PLENTY:
            return "strong"
        doubtful = rank == "weak" and self.expected >= USUAL or rank == "strong" and self.expected <= FEW_GOALS
        return "middling" if doubtful else rank

    @property
    def defence(self):
        rank = level(self.ratings[self.defence_key])
        doubtful = (rank == "weak" and self.expected_against <= FEW_GOALS
                    or rank == "strong" and self.expected_against >= MANY_GOALS)
        return "middling" if doubtful else rank


    @property
    def goals(self):
        """How much the forecast expects from them: "few", "some" or "many"."""
        return "few" if self.expected < FEW_GOALS else "many" if self.expected >= MANY_GOALS else "some"

    # Words that depend on the predicted formation. Without one, no shape is named.
    @property
    def wide(self):
        return {4: "full-back", 3: "wing-back", 5: "wing-back"}.get(self.back, "wide defender")

    @property
    def block(self):
        return {4: "Two banks of four", 3: "Wing-backs back to make a five, the midfield tight in front",
                5: "Five across the back, the midfield tight in front"}.get(self.back, "Two close lines")

    @property
    def extra_forward(self):
        return "a second striker" if self.front == 1 else "another forward"


def gap(us, them):
    """Percentage points between the two chances of winning, as shown. Up to LEVEL they count as equal."""
    return abs(int(us.percent[:-1]) - int(them.percent[:-1]))


def total_goals(us, them):
    return us.expected + them.expected


def situation(us, them):
    lead = us.win - them.win
    return "favourite" if lead >= FAVOURITE else "underdog" if lead <= -FAVOURITE else "even"


def stronger_late(us, them):
    """We score after half-time and they concede there, one of the two clearly, and they are not strong then."""
    return not them.is_("second_half_for", "strong") and (
        us.is_("second_half_for", "strong") and not them.is_("second_half_against", "strong")
        or them.is_("second_half_against", "weak") and not us.is_("second_half_for", "weak"))


def corner_chance(us, them):
    if not {"corners_for", "corners_against"} <= set(us.ratings) & set(them.ratings):
        return False  # a league may lack corners even when the opponent's has them
    return (us.is_("corners_for", "strong") and not them.is_("corners_against", "strong")
            or them.is_("corners_against", "weak") and not us.is_("corners_for", "weak"))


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
        "{our} defence is the best thing they bring to this one, so let the match be about it. A low score suits them.",
        "Make {them} work through a settled defence and wait. {us} don't need many attacks if they give little away."],
        "defence", "attack"),
    "Keep it close and use the corners": ([
        "Open play may not give {us} much, so make dead balls count. Stay close on the score and treat each corner as a real chance.",
        "Defend first, and when {us} do get forward, make sure it ends in a shot or a corner."],
        "corners_for", "corners_against"),
    "Protect the box first": ([
        "{us} can't afford an open match. Give up space far from goal, guard the area in front of it, and attack only when the cover is in place.",
        "Start from the back: fewer bodies forward, more in front of goal, and no hurry to make the match exciting.",
        "The danger is conceding first and having to chase. {us} should fill the space in front of goal and make {them} earn every yard.",
        "Make this a match about {our} box. If {them} are kept out of it for an hour, the pressure moves to them."],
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
        "{them} offer little going forward, so play the match in their half. Win the ball back early and start again.",
        "Squeeze the pitch. With {their} attack this quiet, {us} can hold a high line and keep the pressure on.",
        "Territory is the aim. The more of this match is played near {their} goal, the less can go wrong at the other end.",
        "{us} can afford to be brave here. Keep numbers up the pitch and give {them} no rest between attacks."],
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
STARTS_FAST = {"Take charge early", "Pin them back", "Go at their defence", "Outscore them", "Attack with cover behind"}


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


def describe_approach(us, them, forecast, mixed):
    name, other, total = choose_approach(us, them), choose_approach(them, us), total_goals(us, them)
    ways, ours, theirs = APPROACHES[name]
    text = us.choose(ways, them).format(us=us.name, them=them.name, our=us.whose, their=them.whose)
    special = list(twists(us, them))
    if special:
        text += f" {us.choose(special, them, 'twist')}"
    if name in WAITING and other in WAITING:
        text += (f" {them.name} have reasons to wait too, so the first goal may change both plans."
                 if name != other or total >= CLOSE_GAME else " Both sides have the same reason to be careful, so expect a slow start.")
    elif name not in WAITING and other not in WAITING and total >= CLOSE_GAME:
        text += f" {them.name} have reasons to attack as well, so the match could open up."
    keys = {"attack": "attack_key", "defence": "defence_key"}
    pairs = [(side, getattr(side, keys[key]) if key in keys else key) for side, key in ((us, ours), (them, theirs))]
    parts = [side.show(key, mixed) for side, key in pairs if key in side.ratings]
    chances = f"Forecast: {us.name} win {us.percent}, draw {forecast['draw']}%, {them.name} win {them.percent}"
    return {"name": name, "text": text, "evidence": "; ".join([chances, *parts])}


# ---------------------------------------------------------------- The phases

class Board(NamedTuple):
    """How a rule would look on a pitch. Our suggestion, never a measured position."""
    line: int      # the back line, from our goal (0) to theirs (100): 15 deep, 35 normal, 55 high
    length: int    # from the back line to the furthest forward: short means compact
    width: int     # 40 narrow, 80 wide
    forward: int   # players committed beyond halfway


OPEN_PLAY = {"Without the ball", "With the ball", "First half", "After half-time"}


def draw_board(phase, shape, us, them):
    """The rule's shape, moved up a little for a favourite and back for an underdog.

    That keeps the two teams' boards consistent: the side with more of the game
    stands higher, the other lower.
    """
    shift = {"favourite": 4, "even": 0, "underdog": -4}[situation(us, them)] if phase in OPEN_PLAY else 0
    line = shape.line + shift
    return {"line": line, "length": min(shape.length, 95 - line), "width": shape.width, "forward": shape.forward}


def without_the_ball(us, them, careful):
    """(ways to say what to do, why, [(side, rating it rests on)] or evidence in words, how it looks)

    All the ways of one rule must fit its one board.
    """
    danger, guard = them.attack_key, us.defence_key
    state = situation(us, them)
    shoots_a_lot = them.is_("shots_for", "strong") and them.rank("shots_for") - them.rank("xg_for") >= 0.25
    if shoots_a_lot and "xg_for" in them.ratings:
        return ([f"Let {them.name} shoot from distance. Hold the edge of the box and don't rush out to block everything.",
                 f"Give up the long shot before the short one: stay on your feet in the box and leave {them.name} the poor angles."],
                f"{them.fact('shots_for')}, but only {them.ratings['xg_for']['value']:.1f} xG comes from them",
                [(them, "shots_for"), (them, "xg_for")],
                Board(28, 30, 50, 2))
    if them.attack == "strong" and us.defence == "weak" and not careful:
        return (["Attack, but be ready to run back: once the ball is lost, everyone except the front line gets behind it at once.",
                 f"Never leave the back line alone. Someone sits in front of it in every attack, because {them.name} will punish an open middle."],
                f"{them.fact(danger)}, and {us.fact(guard)}", [(them, danger), (us, guard)],
                Board(28, 34, 52, 3))
    if them.attack == "strong" and us.defence == "weak":
        return ([f"Defend in two tight lines near your own box and accept less of the ball. Make {them.name} play in front of you.",
                 "Keep one midfielder sitting in front of the centre-backs all match, even when the ball is at the other end.",
                 f"Drop ten metres deeper than usual and close the middle. If {them.name} go anywhere, let it be the outside.",
                 "Get eight players behind the ball before anyone goes to win it back."],
                f"{them.fact(danger)}, and {us.fact(guard)}", [(them, danger), (us, guard)],
                Board(18, 30, 45, 1))
    if them.attack == "strong" and us.defence == "strong":
        return ([f"Keep the usual line. {us.name} defend well enough not to retreat, so stay together and make {them.name} find a way through.",
                 f"Trust the back line and help it early: the nearest midfielder drops in whenever {them.name} get near the box."],
                f"{them.fact(danger)}, but {us.fact(guard)}", [(them, danger), (us, guard)],
                Board(33, 33, 55, 3))
    if them.attack == "strong":
        if state == "favourite":
            return ([f"Guard against the quick attack: two midfielders stay behind the ball every time {us.name} go forward.",
                     f"When the ball is lost, the first job is to slow {them.name} down, not to win it straight back."],
                    them.fact(danger), [(them, danger)],
                Board(38, 38, 60, 3))
        return ([f"{us.block}, no gaps between them, and patience. Let {them.name} have the ball where it can't hurt.",
                 "Defend the width of the box and little else. The " + us.wide + "s stay home until the ball is safe.",
                 f"Stay narrow and make {them.name} go round. Nobody leaves the line to chase the ball alone."],
                them.fact(danger), [(them, danger)],
                Board(24, 28, 45, 1))
    if them.attack == "weak":
        if us.defence == "weak":
            return ([f"Don't drop off out of habit. Meet {them.name} around halfway and make them prove they can play through.",
                     "Keep it simple at the back: clear first, build later. This attack needs help to score, so don't provide any."],
                    f"{them.fact(danger)}. {us.fact(guard)}", [(them, danger), (us, guard)],
                Board(40, 32, 55, 3))
        if careful or state == "underdog":
            return ([f"There is no need to camp on the edge of the box. Hold the line higher and keep {them.name} further out.",
                     "Defend from halfway, stay close together, and don't give away cheap free-kicks near goal."],
                    them.fact(danger), [(them, danger)],
                Board(42, 33, 58, 3))
        return ([f"Step up and squeeze. Hold the back line near halfway and try to win the ball in {their_half(them)}.",
                 f"Leave only two or three back and crowd {them.name} high up the pitch.",
                 "Win it back within a few seconds of losing it. If that fails, get into shape and go again."],
                them.fact(danger), [(them, danger)],
                Board(46, 34, 65, 5))
    if us.defence == "weak":
        return ([f"Bring the back line a few metres deeper and keep the {us.wide}s home until {them.name} are pinned in.",
                 "Cut out the self-inflicted chances: no risky passes across your own box, and always one more defender than they have forwards.",
                 "Defend with one more than you need. If that costs an attacker, accept it until the score says otherwise."],
                us.fact(guard), [(us, guard)],
                Board(28, 33, 52, 2))
    if us.defence == "strong":
        return ([f"Hold a normal line and be choosy about when to jump out. Let {them.name} make the mistake.",
                 f"Stay in shape and dare {them.name} to break it down. No one needs to take a risk to win the ball."],
                f"{us.fact(guard)}. {them.fact(danger)}", [(us, guard), (them, danger)],
                Board(36, 33, 58, 3))
    return (["Set up around halfway and go to the ball together or not at all. The gaps matter more than who has possession.",
             f"Start in the middle third, and drop together once {them.name} get past the first line.",
             "Block the pass through the middle first; the player on the ball comes second."],
            f"{them.fact(danger)}. {us.fact(guard)}", [(them, danger), (us, guard)],
                Board(37, 34, 58, 3))


def their_half(them):
    return f"{them.whose} half"


def with_the_ball(us, them, careful):
    ours, theirs, recent = us.attack_key, them.defence_key, us.recent
    state = situation(us, them)
    if recent.harmless >= 3:
        return (["Turn down the early shot. One more pass into the box is worth more than three efforts from outside it.",
                 "Wait for the better shot: work it into the box instead of shooting on sight."],
                f"In {recent.harmless} of the {us.span} {us.name} had at least an average number of shots but below-average chances",
                f"{recent.harmless} of {recent.played} matches with enough shots and too little xG",
                Board(42, 42, 58, 5))
    if recent.wasted >= 3 and us.attack != "weak":
        return (["Don't change the way in. Put an extra body in the box for the rebound and keep making the same chances.",
                 "Keep getting to the same places, and choose placement over power when the chance comes.",
                 "Trust the chances to come, and practise the finish: low, across the goalkeeper, one touch fewer.",
                 f"Keep the pressure on after a miss. Get two players following in every shot, because {them.name} can't clear them all.",
                 "Stay with it if the first chance or two go begging. Tearing up the plan would be the bigger mistake."],
                f"{us.name} had good chances and wasted them in {recent.wasted} of the {us.span}",
                f"{recent.wasted} of {recent.played} matches with at least average xG and {FINISHING} or more goals fewer than that",
                Board(44, 44, 62, 6))
    if us.attack == "strong" and them.defence == "weak":
        return ([f"Go early and go often. Get five players into the last third and make {them.name} defend one attack after another.",
                 "Play at a high tempo and look for the second goal as soon as the first goes in.",
                 f"Attack quickly after winning the ball, before {them.name} can get set."],
                f"{us.fact(ours)}, and {them.fact(theirs)}", [(us, ours), (them, theirs)],
                Board(50, 42, 70, 5))
    if us.attack == "strong" and them.defence == "strong":
        return ([f"Move the ball from side to side quickly and wait for {them.name} to shift too late. Don't force the pass through a crowd.",
                 "Mix it up. If the way through the middle is shut, change sides or shoot when the box opens; don't keep trying the same door."],
                f"{us.fact(ours)}, but {them.fact(theirs)}", [(us, ours), (them, theirs)],
                Board(46, 42, 80, 5))
    if us.attack == "strong":
        more = f"Send the {us.wide}s forward one at a time, never both." if us.defence == "weak" else f"Let one {us.wide} join every attack."
        return ([f"Get the forwards on the ball early and often. {more}",
                 f"Play forward at the first good chance to. {more}"],
                us.fact(ours), [(us, ours)],
                Board(45, 42, 68, 5))
    if them.defence == "weak" and careful:
        return ([f"Attack seldom, but properly. With the cover in place, get three into the box at once and make {them.name} deal with it.",
                 f"Wait for {them.name} to come out, then attack the space they leave with three runners.",
                 f"When the ball is won, look for the space behind {them.whose} back line first, with three players breaking together."],
                them.fact(theirs), [(them, theirs)],
                Board(30, 50, 55, 3))
    if them.defence == "weak":
        if us.attack == "weak":
            return ([f"Commit one more player forward than usual. If {us.name} are cautious here, they may not get a better invitation.",
                     f"Ask the question more often: get the ball into the box early and see how {them.name} cope.",
                     "Send midfielders into the box in every attack, so there are at least three players to aim at."],
                    f"{them.fact(theirs)}. {us.fact(ours)}", [(them, theirs), (us, ours)],
                Board(44, 44, 62, 6))
        return ([f"Take defenders on and make {them.name} turn. Any attack that ends in a shot from inside the box is a good one.",
                 f"Test {them.name} in the first ten minutes and keep doing whatever unsettles them.",
                 "Play into the box sooner than usual: it has not taken much to get chances against this defence."],
                them.fact(theirs), [(them, theirs)],
                Board(46, 42, 68, 5))
    if them.defence == "strong":
        if us.attack == "weak":
            return (["Choose three or four attacks to go all in on, with runners from midfield, and rest on the ball in between.",
                     "Fewer, better attacks. Hold the ball until there are three in the box, and don't waste it on hopeful shots.",
                     "Go direct when it is on: the fewer passes needed near this defence, the better."],
                    f"{them.fact(theirs)}, and {us.fact(ours)}", [(them, theirs), (us, ours)],
                Board(34, 48, 58, 4))
        return ([f"Get up the pitch quickly before {them.name} are set; once they are, keep it and start again.",
                 f"Look for the space behind the {them.wide}s and play into it early. Slow attacks will suit the defence.",
                 "Take the shot when a clear one comes: there may not be many."],
                them.fact(theirs), [(them, theirs)],
                Board(38, 48, 70, 4))
    if us.attack == "weak":
        if recent.blanks >= OFTEN:
            return ([f"Put {us.extra_forward} on, or push a midfielder right up into the front line. The usual way has not been bringing goals.",
                     f"Change something in attack: {us.extra_forward}, or a midfielder told to stay in the box."],
                    f"{us.name} failed to score in {recent.blanks} of the {us.span}. {us.fact(ours)}", [(us, ours)],
                Board(42, 46, 60, 5))
        return (["Get help to the front line faster. Two midfielders should reach the box whenever the ball goes wide.",
                 "Get higher up before losing it: play forward sooner and win throw-ins and corners there.",
                 "Give the front players more company, even at the cost of a pass or two in midfield."],
                us.fact(ours), [(us, ours)],
                Board(42, 42, 65, 5))
    if state == "underdog":
        return (["Make the first pass after winning the ball go forward, and have two runners ready for it.",
                 "Use the ball to rest as well as to attack: two or three calm minutes after every hard spell."],
                f"{us.fact(ours)}. {them.fact(theirs)}", [(us, ours), (them, theirs)],
                Board(32, 48, 60, 3))
    return ([f"Keep it, move it, and speed up only in the last third. Losing it in midfield is the likeliest way to give {them.name} a goal.",
             "Overload one side, then switch to the other. Average defences are easiest to beat when they are moving.",
             f"Get an extra player between {them.whose} midfield and defence, and look for him first."],
            f"{us.fact(ours)}. {them.fact(theirs)}", [(us, ours), (them, theirs)],
                Board(44, 42, 72, 5))


def corners(us, them, careful):
    """None when corners look ordinary for both."""
    attacking, defending = corner_chance(us, them), corner_chance(them, us)
    if attacking and defending:
        return ([f"Expect corners at both ends. Send the tall players up for {us.whose}, and have them back at once for {them.whose}.",
                 "Prepare both kinds: a rehearsed routine to attack with, and a named marker for every runner when defending."],
                f"{us.fact('corners_for')}. {them.fact('corners_for')}", [(us, "corners_for"), (them, "corners_for")],
                Board(46, 46, 42, 6))
    if attacking:
        if them.is_("corners_against", "weak"):
            return (["Rehearse two corner routines this week, one short and one to the near post.",
                     "Send both centre-backs up for every corner and keep two quick players on halfway.",
                     "When an attack stalls, play for the corner instead of turning back."],
                    f"{them.fact('corners_against')}", [(them, "corners_against")],
                Board(50, 44, 40, 8))
        return (["Vary the delivery. With this many corners, the same one each time gets easier to defend.",
                 "Leave a player on the edge of the box for the clearance, so that one corner becomes two."],
                f"{us.fact('corners_for')}", [(us, "corners_for")],
                Board(48, 44, 42, 7))
    if defending:
        if us.is_("corners_against", "weak"):
            return (["Clear it up the pitch or out for a throw before giving away a corner. When one comes, everyone is back.",
                     f"Spend time on defending corners. Put the best header on {them.whose} main target and a player on each post."],
                    f"{us.fact('corners_against')}, and {them.fact('corners_for')}", [(us, "corners_against"), (them, "corners_for")],
                Board(8, 20, 35, 0))
        return ([f"Pick the markers for corners before kick-off and leave one player up to keep {them.name} honest.",
                 "Don't let one corner become three: attack the first ball and push out together."],
                f"{them.fact('corners_for')}", [(them, "corners_for")],
                Board(10, 45, 38, 1))
    return None


def first_half(us, them, careful):
    ours, theirs = us.recent, them.recent
    trailed = f"Behind at half-time: {ours.behind} of {ours.halves} matches. Level or ahead: {ours.halves - ours.behind}"
    if ours.behind >= OFTEN and not careful:
        return (["Go forward from the start, but keep an extra player back at every attack until the first half-hour is done.",
                 "Concentrate at the back in the opening spell. The plan is to attack, and an early goal against would spoil it.",
                 f"Attack with a safety net early on: {us.wide}s take turns, and nobody loses the ball in front of his own box."],
                f"{us.name} were behind at half-time in {ours.behind} of the {us.span}", trailed,
                Board(42, 42, 60, 4))
    if ours.behind >= OFTEN:
        return (["Play the first twenty minutes safely: long clearances if needed, no risks near your own goal.",
                 "Treat reaching half-time level as a job in itself. Nothing clever in the opening spell.",
                 "Start with the more careful of the two likely midfields and change it later if needed."],
                f"{us.name} were behind at half-time in {ours.behind} of the {us.span}", trailed,
                Board(26, 32, 50, 2))
    if theirs.behind >= OFTEN and us.approach in STARTS_FAST:
        return ([f"Start fast. Put {them.name} under pressure in the first quarter of an hour, before they settle.",
                 f"Win the first ten minutes: get forward from kick-off and make {them.name} defend at once."],
                f"{them.name} were behind at half-time in {theirs.behind} of their {them.span}",
                f"Behind at half-time: {theirs.behind} of {theirs.halves} matches. Goals before half-time: {theirs.before_for} scored, "
                f"{theirs.before_against} conceded",
                Board(50, 40, 68, 6))
    if them.is_("first_half_for", "strong") and them.attack != "weak" and them.goals != "few":
        return ([f"Weather the start. Slow every restart down and don't give {them.name} an early goal to sit on.",
                 f"Take the speed out of the opening half-hour; that is when {them.name} need watching."],
                them.fact("first_half_for"), [(them, "first_half_for")],
                Board(28, 32, 52, 2))
    if us.is_("first_half_for", "strong") and us.approach in STARTS_FAST:
        return (["Go for the early goal. Put the strongest front line out from the start instead of saving anyone.",
                 "Set the pace straight from kick-off, while everyone is fresh."],
                us.fact("first_half_for"), [(us, "first_half_for")],
                Board(48, 42, 68, 6))
    return None


def after_half_time(us, them, careful):
    ours, theirs = us.recent, them.recent
    leaky, finish = us.is_("second_half_against", "weak"), them.is_("second_half_for", "strong")
    state = situation(us, them)
    if finish and leaky:
        return (["Have two changes ready before the hour, in midfield and out wide, and make them while it is still level.",
                 "Plan for tired legs: fresh midfielders by minute 60, and a deeper line for the last twenty.",
                 "Slow the game down after the break. Every stoppage and every calm spell on the ball helps."],
                f"{them.fact('second_half_for')}, and {us.fact('second_half_against')}",
                [(them, "second_half_for"), (us, "second_half_against")],
                Board(24, 30, 48, 2))
    if us.is_("second_half_for", "strong") and them.is_("second_half_against", "weak"):
        return (["Bring the first attacking change on around minute 55 and keep the pressure up; this is the half to win it in.",
                 f"Raise the tempo straight after the restart and make {them.name} hold out for forty-five minutes.",
                 "Save something for this: a quick forward off the bench on the hour could matter more than one from the start."],
                f"{us.fact('second_half_for')}, and {them.fact('second_half_against')}",
                [(us, "second_half_for"), (them, "second_half_against")],
                Board(48, 42, 68, 6))
    if them.is_("second_half_against", "weak") and careful:
        return (["If it is still close with half an hour left, that is the moment to add a forward. Not before.",
                 f"Save the quickest forward for the last half-hour, when {them.name} are worth running at."],
                them.fact("second_half_against"), [(them, "second_half_against")],
                Board(36, 42, 60, 4))
    if them.is_("second_half_against", "weak"):
        return ([f"Add {us.extra_forward} with half an hour left if it is level. {them.name} are worth testing then.",
                 f"Keep attacking late, whatever the score. This is when {them.name} have been easiest to score against."
                 if theirs.after_against > theirs.before_against else
                 f"Don't settle after the break. {them.name} are still there to be scored against.",
                 "Use the bench to add pace, not to protect what you have."],
                them.fact("second_half_against"), [(them, "second_half_against")],
                Board(44, 44, 66, 5))
    if finish and (them.attack == "weak" or them.goals == "few"):
        ways = ([f"Stay as organised after the break as before it. This is when {them.name} have done well.",
                 f"Keep the shape for the whole second half. {them.name} have been a better side in it than their chances today suggest."]
                if careful else
                [f"Keep the pressure on after the break, with one midfielder holding behind it. This is when {them.name} have done well.",
                 f"Don't let the level drop after the break, which is when {them.name} have done well. Keep going for the next goal."])
        return (ways, them.fact("second_half_for"), [(them, "second_half_for")],
                Board(36, 34, 58, 3) if careful else Board(42, 36, 62, 4))
    if finish and state == "favourite":
        return ([f"Don't ease off after the break. Keep two midfielders behind the ball at all times, because {them.name} can still score.",
                 f"Bring on a fresh holding midfielder around the hour, so that going for more doesn't open the door to {them.name}."],
                them.fact("second_half_for"), [(them, "second_half_for")],
                Board(38, 38, 60, 4))
    if finish:
        return ([f"Have two changes ready before the hour. If {them.name} are on top after the break, act at once.",
                 "Come out for the second half in a tight shape and get through the first fifteen minutes before opening up.",
                 f"Keep a fast player fresh for the last half-hour: if {them.name} push up, there will be room behind them."],
                them.fact("second_half_for"), [(them, "second_half_for")],
                Board(30, 32, 52, 2))
    if leaky:
        return (["Refresh the midfield by the hour, even if it is going well.",
                 "Take fewer risks after the break than before it, and keep an extra midfielder on for the last half-hour.",
                 "Use the first two changes on defensive legs unless the score demands otherwise."],
                us.fact("second_half_against"), [(us, "second_half_against")],
                Board(30, 33, 52, 3))
    if us.is_("second_half_for", "strong"):
        return (["Level at the break is fine. Keep the same plan and add a forward for the last twenty-five minutes.",
                 "Hold back one attacking change for the last half-hour, when it is most likely to pay.",
                 f"Come out after the break looking for a goal, and make {them.name} deal with two fresh forwards by minute 65."],
                us.fact("second_half_for"), [(us, "second_half_for")],
                Board(42, 42, 62, 5))
    if us.is_("second_half_for", "weak"):
        return (["Don't leave it late. If it is level after an hour, make the attacking change then, not in the last ten minutes.",
                 "Try something new at half-time if it isn't working. Waiting has not brought many goals."],
                us.fact("second_half_for"), [(us, "second_half_for")],
                Board(44, 44, 64, 5))
    if them.is_("second_half_for", "weak"):
        return ([f"Be brave with the changes. {them.name} are less likely than most to punish it in the second half.",
                 "Push a defender into midfield for the last half-hour if a goal is needed."],
                them.fact("second_half_for"), [(them, "second_half_for")],
                Board(44, 42, 64, 5))
    more = ours.after_for - ours.after_against
    do = (["Stay with the team that started for an hour unless it is clearly going wrong.",
           "Make like-for-like changes and keep the shape. The second half has been balanced enough not to need a gamble."]
          if state != "underdog" else
          ["Keep the same shape into the last half-hour, then send on one fresh forward to run at tired defenders.",
           "Get to the hour in touch, then use two changes together to lift the pace."])
    kind = "even" if more == 0 else "ahead" if more > 0 else "behind"
    return (do, f"{us.name} are {kind} on second-half goals in the {us.span}: {ours.after_for} scored, {ours.after_against} conceded",
            f"Before half-time: {ours.before_for} scored, {ours.before_against} conceded",
                Board(38, 38, 58, 4))


def some(count, total):
    """How to refer to part of a small group: "both", "all 3", "2 of them"."""
    if count == total:
        return "it" if total == 1 else "both" if total == 2 else f"all {total}"
    return f"{count} of them"


def leads(side, whose):
    """(sentence, evidence) on what became of a team's half-time leads."""
    recent = side.recent
    end = f"failed to win {some(recent.slipped, recent.led)}" if recent.slipped else f"won {some(recent.kept, recent.led)}"
    return (f"{side.name} led at half-time in {recent.led} of {whose} {side.span} and {end}",
            f"Half-time leads: {recent.led}. Won: {recent.kept}. Not won: {recent.slipped}.{weak_evidence(recent.led)}")


def deficits(side, whose):
    recent = side.recent
    end = f"avoided defeat in {some(recent.rescued, recent.behind)}" if recent.rescued >= 2 else f"lost {some(recent.beaten, recent.behind)}"
    return (f"{side.name} were behind at half-time in {recent.behind} of {whose} {side.span} and {end}",
            f"Behind at half-time: {recent.behind}. Lost: {recent.beaten}. Drawn or won: {recent.rescued}.{weak_evidence(recent.behind)}")


def loses_leads(recent):
    return recent.slipped >= 2 and recent.slipped / recent.led >= 0.3


def if_ahead(us, them, careful):
    ours, theirs = us.recent, them.recent
    if loses_leads(ours) and careful:
        return (["Keep the block where it is. Dropping deeper after scoring is the thing to avoid, so leave two players up for the break.",
                 "Stay with the plan that earned the lead, and use the next clear break to go for a second goal.",
                 f"Don't invite {them.name} any closer. Hold the same line as at 0-0 and keep two outlets up front."],
                *leads(us, "the"),
                Board(28, 42, 54, 2))
    if loses_leads(ours):
        return (["Go for the second goal. Don't drop off, and don't take a forward off to defend a one-goal lead.",
                 "Keep attacking and stay up the pitch. Sitting on it is the thing to avoid.",
                 "Hold on to the ball instead of clearing it, and make the next change an attacking one.",
                 f"Play the next ten minutes as if it were still level. {them.name} should get no signal that there is something to protect."],
                *leads(us, "the"),
                Board(36, 42, 64, 5))
    if theirs.rescued >= 2:
        return ([f"One goal may not be enough. Keep two players up so that {them.name} can't throw everyone forward.",
                 f"Expect a response from {them.name}. Take time over every restart and keep two outlets up front.",
                 f"Don't open the match up. Make {them.name} come through a set defence, and be ready for the space behind them."],
                *deficits(them, "their"),
                Board(28, 42, 55, 2))
    if ours.led >= 3 and not ours.slipped:
        return (["Trust the usual routine: keep the shape, slow the game, and add to the lead only when it is on.",
                 "See it out calmly. This has been going well, so there's no need for an early switch to an extra defender.",
                 f"Keep doing what earned the lead, and let {them.name} be the ones who have to change."],
                *leads(us, "the"),
                Board(32, 36, 56, 3))
    if theirs.beaten >= 3:
        return ([f"Slow it right down and make {them.name} come out. The space for a second goal should open up by itself.",
                 f"Take the pace out of it. {them.name} have to open up, so keep two quick players high."],
                *deficits(them, "their"),
                Board(28, 42, 54, 2))
    forecast = f"The forecast expects {us.expected:.1f} goals from {us.name} and {them.expected:.1f} from {them.name}"
    detail = f"Half-time leads in the {us.span}: {ours.led}. Won: {ours.kept}"
    if them.goals == "some":
        return ([f"Stay in shape and stay awake: one chance is all {them.name} need. Keep two up front to give them something to worry about.",
                 f"Keep the ball when you can and the distances short when you can't. {them.name} will get a chance or two, so the next goal matters.",
                 f"Manage it, don't bury it. Slow the restarts, guard the middle, and take the second goal if {them.name} leave the door open."],
                forecast, detail, Board(30, 40, 56, 2))
    if them.goals == "many":
        return ([f"Stay switched on. Keep the block tight and one player high, because {them.name} should still get chances.",
                 f"Protect the middle first and the lead will look after itself; give {them.name} the flanks if they want them."],
                forecast, detail, Board(28, 34, 48, 1))
    return ([f"Carry on as before. {them.name} are not expected to score many, so keep the ball and wait for the second goal.",
             f"Ask {them.name} to come out, and pick them off when they do. No need to retreat, no need to rush.",
             "Use the lead to play: longer spells on the ball, fewer risks, and a second goal when it offers itself."],
            forecast, detail, Board(34, 38, 64, 4))


def if_behind(us, them, careful):
    ours, theirs = us.recent, them.recent
    if ours.rescued >= 2:
        return (["Stay calm and stick to the plan until the hour. There is no need to throw everyone forward early.",
                 "Give it time before gambling: one attacking change at first, and a second in the last fifteen minutes.",
                 f"Don't let one goal change the plan. Get the next chance right and make {them.name} worry."],
                *deficits(us, "the"),
                Board(42, 40, 62, 4))
    if loses_leads(theirs):
        return ([f"Keep pushing. Get the ball into the box often and make {them.name} defend their lead.",
                 f"Push a midfielder up into the front line. A one-goal lead has not been comfortable for {them.name}.",
                 f"Add a forward before the hour and keep {them.name} busy at the back."],
                *leads(them, "their"),
                Board(50, 42, 68, 6))
    if ours.beaten >= 3:
        return (["Change the shape at half-time, not after seventy minutes. Put " + us.extra_forward + " on and accept the risk.",
                 "Act early: two attacking changes by minute 55. Waiting for it to turn has not worked.",
                 f"Don't wait for the bench to save it late. Push the {us.wide}s on at once and swap a midfielder for a forward at the break.",
                 f"Give {them.name} a new problem straight after the goal: {us.extra_forward}, and a midfielder pushed on behind the front line."],
                *deficits(us, "the"),
                Board(48, 44, 66, 6))
    if theirs.led >= 3 and not theirs.slipped:
        return ([f"Go for it before the last quarter of an hour. {them.name} have closed these matches out, so don't let them get settled.",
                 f"Raise the risk by the hour, with an extra forward and the {us.wide}s up. {them.name} have not let a half-time lead go lately."],
                *leads(them, "their"),
                Board(50, 42, 72, 7))
    hope = {"many": "likely enough", "some": "possible", "few": "possible but not likely"}[us.goals]
    return (["Bring the first attacking change forward to the hour, and get midfielders closer to the front line.",
             "Take a little more risk every ten minutes rather than all of it at the end.",
             f"Go back to what the plan was, only quicker: restart fast, play forward sooner, and don't let {them.name} catch their breath.",
             f"Push one {us.wide} up for good and let the midfield cover him. That is an extra attacker without using a change.",
             f"Win the ball higher up. {them.name} will be tempted to protect the lead, so move ten metres forward and stay there."],
            f"The forecast expects {us.expected:.1f} goals from {us.name}, so a way back is {hope}",
            f"Behind at half-time in the {us.span}: {ours.behind}. Drawn or won: {ours.rescued}", Board(42, 42, 64, 5))


# Five phases are always there. Corners or the first half may join them, but not both.
PHASES = [("Without the ball", without_the_ball), ("With the ball", with_the_ball), ("Corners", corners), ("First half", first_half),
          ("After half-time", after_half_time), ("If ahead", if_ahead), ("If behind", if_behind)]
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


def make_sides(home, away, forecast, formations=None):
    """Both teams with their part of the forecast. home and away are teams as gameplan.py builds them.

    formations: {"home": "4-3-3", ...} from the predicted lineups, where we have them.
    """
    goals, chances, formations = forecast["expected_goals"], forecast["probs"], formations or {}
    first, _, last = whole_percents([chances[key] for key in ("home", "draw", "away")])
    sides = {"home": Side(home, chances["home"], goals["home"], goals["away"], first, formations.get("home")),
             "away": Side(away, chances["away"], goals["away"], goals["home"], last, formations.get("away"))}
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


def one_sentence(text):
    """Two facts joined into one sentence need only one capital letter."""
    return text.replace(", and The ", ", and the ").replace(", but The ", ", but the ")


def tactics_card(us, them, probs, mixed):
    """One team's approach and instructions. careful: the approach is to wait, so no phase may say charge."""
    found, careful = [], choose_approach(us, them) in WAITING
    for phase, rule in PHASES:
        if phase == "First half" and found[-1]["phase"] == "Corners":
            continue
        answer = rule(us, them, careful)
        if not answer:
            continue
        ways, because, support, shape = answer  # support: ratings, or words if the rule rests on counts alone
        measured = isinstance(support, list)
        found.append({
            "phase": phase, "do": us.choose(ways, them, phase),
            "because": f"{one_sentence(name_league_once(because, us.league, them.league))}.",
            "evidence": "; ".join(side.show(key, mixed) for side, key in support) if measured else support,
            "kind": "measured" if measured else "judgement", "measures": [key for _, key in support] if measured else [],
            "board": draw_board(phase, shape, us, them)})
    return {"approach": describe_approach(us, them, probs, mixed), "instructions": found}
