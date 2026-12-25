"""What to do once somebody has scored, and what each team's recent half-time leads and deficits say about it.

The rules work like those in phases.py. They rest on counts from the last ten
matches or on the forecast, so all of them are judgement, never "measured".
"""
from footy.postmortem import weak_evidence
from footy.side import Board


def wide_or(men):
    return men.of("wide men") or men.wide


def some(count, total):
    """How to refer to part of a small group: "both", "all 3", "2 of them"."""
    if count == total:
        return "it" if total == 1 else "both" if total == 2 else f"all {total}"
    return f"{count} of them"


def leads(side, whose):
    """(sentences, evidence) on what became of a team's half-time leads."""
    recent = side.recent
    end = f"failed to win {some(recent.slipped, recent.led)}" if recent.slipped else f"won {some(recent.kept, recent.led)}"
    kept = f"held on in {recent.kept or 'none'}" if recent.led > 1 else "held on" if recent.kept else "didn't hold on"
    return ([f"{side.name} led at half-time in {recent.led} of {whose} {side.span} and {end}.",
             f"In {whose} {side.span}, {side.name} were ahead at the break {times(recent.led)} and {kept}.",
             f"{side.name} took {'a lead' if recent.led == 1 else f'{recent.led} leads'} into half-time over {whose} {side.span} and "
             f"{f'won {some(recent.kept, recent.led)}' if recent.kept else 'won none of those matches'}."],
            f"Half-time leads: {recent.led}. Won: {recent.kept}. Not won: {recent.slipped}.{weak_evidence(recent.led)}")


def deficits(side, whose):
    recent = side.recent
    end = f"avoided defeat in {some(recent.rescued, recent.behind)}" if recent.rescued >= 2 else f"lost {some(recent.beaten, recent.behind)}"
    return ([f"{side.name} were behind at half-time in {recent.behind} of {whose} {side.span} and {end}.",
             f"{side.name} trailed at the break {times(recent.behind)} in {whose} {side.span}, and took something from {recent.rescued or 'none'}"
             f"{'' if recent.behind == 1 else ' of those matches'}.",
             f"{side.name} went in losing in {recent.behind} of {whose} {side.span} and "
             f"{f'lost {some(recent.beaten, recent.behind)}' if recent.beaten else 'lost none of them'} in the end."],
            f"Behind at half-time: {recent.behind}. Lost: {recent.beaten}. Drawn or won: {recent.rescued}.{weak_evidence(recent.behind)}")


def times(count):
    return {1: "once", 2: "twice"}.get(count, f"{count} times")


def loses_leads(recent):
    return recent.slipped >= 2 and recent.slipped / recent.led >= 0.3


def if_ahead(us, them, careful):
    ours, theirs, men, name = us.recent, them.recent, us.men, them.name
    striker, sitters = men.of("strikers") or "one forward", men.called("midfielders")
    outlet = f"{striker} up" if men.players else "two players up"
    if loses_leads(ours) and careful:
        return ([f"Keep the block where it is. Dropping deeper after scoring is the thing to avoid, so leave {outlet} for the break.",
                 f"Stay with the plan that earned the lead, and use the next clear break to go for a second goal against {name}.",
                 f"Don't invite {name} any closer. Hold the same line as at 0-0 and keep an outlet up front.",
                 f"Defend the lead from where it was won, with {sitters} no deeper than before."], *leads(us, "the"), Board(28, 42, 54, 2))
    if loses_leads(ours):
        return ([f"Go for the second goal. Don't drop off, and don't take {striker} off to defend a one-goal lead.",
                 f"Keep attacking and stay up the pitch. Sitting on it against {name} is the thing to avoid.",
                 "Hold on to the ball instead of clearing it, and make the next change an attacking one.",
                 f"Play the next ten minutes as if it were still level. {name} should get no signal that there is something to protect.",
                 f"Leave {men.wide} where they are, up the pitch, and make {name} defend the next attack too."],
                *leads(us, "the"), Board(36, 42, 64, 5))
    if theirs.rescued >= 2:
        return ([f"Don't rely on one goal. Keep {outlet} so that {name} can't throw everyone forward.",
                 f"Expect a response from {name}. Take time over every restart and keep an outlet up front.",
                 f"Don't open the match up. Make {name} come through a set defence, and be ready for the space behind them.",
                 f"Keep {sitters} in front of the defence and wait for {name} to overreach, because the second goal can come from that.",
                 f"Win the ball and keep it for a while: every quiet minute makes {name} more hurried.",
                 f"Stay awake at the restart. Have {sitters} close the middle for the next ten minutes, when {name} may push hardest.",
                 f"Hold the block where it is, and use {striker} as the way out whenever {name} send too many forward."],
                *deficits(them, "their"), Board(28, 42, 55, 2))
    if ours.led >= 3 and not ours.slipped:
        return ([f"Trust the usual routine: keep the shape, slow the game, and add to the lead only when {name} leave a gap.",
                 "See it out calmly. This has been going well, so there's no need for an early switch to an extra defender.",
                 f"Keep doing what earned the lead, and let {name} be the ones who have to change.",
                 f"Give the ball to {sitters}, let the clock run, and make {name} chase it."], *leads(us, "the"), Board(32, 36, 56, 3))
    if theirs.beaten >= 3:
        return ([f"Slow it right down and make {name} come out. The space for a second goal should open up by itself.",
                 f"Take the pace out of the match. {name} have to open up, so keep {striker} high.",
                 f"Make {name} do the running: long spells of passing among {men.called('centre-backs')}, then the quick ball to {striker}.",
                 f"Be patient with the lead. When {name} send more men up, {wide_or(men)} have the room behind them.",
                 f"Let {name} worry. Keep the ball among {sitters} and play forward only when they come to get it.",
                 f"Sit a little, then strike: win it, find {striker}, and look for the goal that ends it."], *deficits(them, "their"), Board(28, 42, 54, 2))
    detail = f"Half-time leads in the {us.span}: {ours.led}. Won: {ours.kept}"
    if them.goals == "some":
        return ([f"Stay in shape and stay awake: one chance is all {name} need. Keep {outlet} to give them something to worry about.",
                 f"Keep the ball when you can and the distances short when you can't. {name} will get a chance or two, so the next goal matters.",
                 f"Manage it, don't bury it. Slow the restarts, guard the middle, and take the second goal if {name} leave the door open.",
                 f"Keep {sitters} home, use the ball to rest, and let {name} be the side that takes the risks."],
                expected(us, them), detail, Board(30, 40, 56, 2))
    if them.goals == "many":
        return ([f"Stay switched on against {name}: the block tight and {striker if men.front == 1 else 'one player'} high, because {name} should still get chances.",
                 f"Protect the middle first and the lead will look after itself; give {name} the flanks if they want them.",
                 f"Close ranks around {men.called('centre-backs')}, and use every clearance to get up the pitch, because {name} should still get chances."],
                expected(us, them), detail, Board(28, 34, 48, 1))
    return ([f"Carry on as before. {name} are not expected to score many, so keep the ball and wait for the second goal.",
             f"Ask {name} to come out, and pick them off when they do. No need to retreat, no need to rush.",
             "Use the lead to play: longer spells on the ball, fewer risks, and a second goal when it offers itself.",
             f"Keep the ball moving through {sitters} and let {name} run after it."], expected(us, them), detail, Board(34, 38, 64, 4))


def expected(us, them):
    ours, theirs = f"{us.expected:.1f}", f"{them.expected:.1f}"
    total = f"{us.expected + them.expected:.1f}"
    return [f"The forecast expects {ours} goals from {us.name} and {theirs} from {them.name}.",
            f"{us.name} {ours}, {them.name} {theirs}: those are the goals the forecast expects.",
            f"On the forecast, {them.name} are worth {theirs} goals here and {us.name} {ours}.",
            f"The forecast has {total} goals in this match, {theirs} of them for {them.name}.",
            f"{them.name} are expected to score {theirs} over the ninety minutes, {us.name} {ours}."]


def if_behind(us, them, careful):
    ours, theirs, men, name = us.recent, them.recent, us.men, them.name
    striker, wide = men.of("strikers") or "the front line", men.wide
    if ours.rescued >= 2:
        return ([f"Stay calm and stick to the plan until the hour. There is no need to throw everyone forward at {name} early.",
                 f"Give it time before gambling: one attacking change at first, and a second against {name} in the last fifteen minutes.",
                 f"Don't let one goal change the plan. Get the next chance right and make {name} worry.",
                 f"Move {wide} up a little, leave the rest alone, and look again after an hour.",
                 f"Hold your nerve: the same men, the same plan, and {striker} fed a little sooner. {us.name} have come back before.",
                 f"Settle first. Two or three minutes on the ball through {men.called('midfielders')}, then go again at {name}.",
                 f"Take the long view: {striker} stays on, the first change comes in midfield, and the risks come last." if men.front == 1 else
                 "Take the long view: the first change comes in midfield, and the risks come last."],
                *deficits(us, "the"), Board(42, 40, 62, 4))
    if loses_leads(theirs):
        return ([f"Keep pushing. Get the ball into the box often and make {name} defend their lead.",
                 f"Push a midfielder up beside {striker}. A one-goal lead has not been comfortable for {name}.",
                 f"Add a forward before the hour and keep {name} busy at the back.",
                 f"Send {wide} up together and play for the next goal at once; {name} have not made a lead look safe."],
                *leads(them, "their"), Board(50, 42, 68, 6))
    if ours.beaten >= 3:
        return ([f"Change the shape at half-time, not after seventy minutes. Put on {us.extra_forward} and accept the risk.",
                 f"Act early: two attacking changes by minute 55. Waiting for it to turn has not worked for {us.name}.",
                 f"Don't wait for the bench to save it late. Push {wide} on at once and swap a midfielder for a forward at the break.",
                 f"Give {name} a new problem straight after the goal: {us.extra_forward}, and a midfielder pushed on behind the front line.",
                 f"Go now, not later: {striker} and one more up front, and {men.called('midfielders')} ten metres higher.",
                 f"Make the first change before the hour and make it a bold one, because {us.name} have rarely come back by waiting.",
                 f"Take off a defender with half an hour left and give {striker} help. The usual caution has not been rewarded."],
                *deficits(us, "the"), Board(48, 44, 66, 6))
    if theirs.led >= 3 and not theirs.slipped:
        return ([f"Go for it before the last quarter of an hour. {name} have closed these matches out, so don't let them get settled.",
                 f"Raise the risk by the hour, with an extra forward and {wide} up. {name} have not let a half-time lead go lately.",
                 f"Take the gamble early: a forward for a midfielder on the hour, and {striker} kept in the box."],
                *leads(them, "their"), Board(50, 42, 72, 7))
    hope = {"many": "likely enough", "some": "possible", "few": "possible but not likely"}[us.goals]
    detail = f"Behind at half-time in the {us.span}: {ours.behind}. Drawn or won: {ours.rescued}"
    return ([f"Bring the first attacking change forward to the hour, and get {men.called('midfielders')} closer to {striker}.",
             f"Take a little more risk against {name} every ten minutes rather than all of it at the end.",
             f"Go back to what the plan was, only quicker: restart fast, play forward sooner, and don't let {name} catch their breath.",
             f"Push {men.one_wide(1)} up for good and let the midfield cover him: an extra attacker without using a change.",
             f"Put a second runner near {striker} and keep the passes forward. {name} have not won it yet.",
             f"Keep the shape for ten minutes, then let {men.called('midfielders')} join {striker} in turn.",
             f"Win the ball higher up. {name} will be tempted to protect the lead, so move ten metres forward and stay there."],
            [f"The forecast expects {us.expected:.1f} goals from {us.name}, so a way back is {hope}.",
             f"With {us.expected:.1f} goals expected from {us.name}, a way back is {hope}.",
             f"The forecast has {us.expected:.1f} goals for {us.name} against {name}: a way back is {hope}.",
             f"A way back is {hope}: {us.name} are expected to score {us.expected:.1f} against {name}."],
            detail, Board(42, 42, 64, 5))
