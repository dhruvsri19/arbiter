"""What to do in each phase of the match, and which facts about both teams it rests on.

Each phase looks at its rules from top to bottom and takes the first that fits, so
the most telling meeting has to stand first. A rule returns

    (ways to say what to do, ways to say why, what it rests on, how it looks on the pitch)

All the ways of one rule must fit its one board. "What it rests on" is a list of
(side, rating), or words where the rule rests on counts from recent matches.
Players are named for the place they hold in our predicted eleven, never for a skill.
"""
from footy.assets import COUNTERPART
from footy.postmortem import FINISHING
from footy.reasons import both, fact, finish, upper, with_count
from footy.scoreline import if_ahead, if_behind
from footy.side import OFTEN, Board, corner_chance, situation

STARTS_FAST = {"Take charge early", "Pin them back", "Go at their defence", "Outscore them", "Attack with cover behind"}


def end_keys(us, them, end):
    """(our rating, theirs) for one end of the pitch: chances, or our own best number if it belongs here.

    A number that tells another story than the one classification of a team is not used.
    """
    keys = (us.attack_key, them.defence_key) if end == "attack" else (us.defence_key, them.attack_key)
    side = "for" if end == "attack" else "against"
    lead = us.lead(*(f"{kind}_{side}" for kind in ("xg", "shots", "target", "goals")))
    if lead and COUNTERPART[lead] in them.ratings:
        return lead, COUNTERPART[lead]  # what the plan builds on
    if not us.asset or us.asset.key == keys[0]:
        return keys
    ours, theirs = us.asset.key, COUNTERPART.get(us.asset.key)
    belongs = ours in (f"shots_{side}", f"target_{side}")
    if belongs and theirs in them.ratings and us.agrees(ours) and them.agrees(theirs):
        return ours, theirs
    return keys


def rests_on(us, them, keys):
    """(why, what it rests on) for our rating and theirs."""
    return both(us, keys[0], them, keys[1]), [(us, keys[0]), (them, keys[1])]


# ---------------------------------------------------------------- Without the ball

def without_the_ball(us, them, careful):
    men, state, name = us.men, situation(us, them), them.name
    wide, backs, sitters = men.wide, men.called("centre-backs"), men.called("midfielders")
    striker = them.men.of("strikers") or f"{them.whose} front line"
    behind = them.men.of("behind the striker")
    keys = end_keys(us, them, "defence")
    why, support = rests_on(us, them, keys)
    building = keys[0] in us.leads and us.agrees(keys[0]) and us.defence == "middling"
    if building and them.attack != "weak" and keys[0] in ("shots_against", "target_against"):
        return (block_shots(us, them), why, support, Board(24, 28, 45, 1) if them.attack == "strong" else Board(32, 32, 52, 2))
    if not (keys[0] in us.leads) and {"shots_for", "xg_for", "shots_against"} <= set(us.ratings) & set(them.ratings) and them.is_("shots_for", "strong") \
            and them.rank("shots_for") - them.rank("xg_for") >= 0.25 and not them.attack == "strong":
        support = [(us, "shots_against"), (them, "shots_for")]
        return ([f"Let {name} shoot from distance. Hold the edge of the box, with {backs} staying on their feet.",
                 f"Give up the long shot before the short one: have {sitters} close the middle and leave {name} the poor angles.",
                 f"Keep {striker} outside the box and let the long shots come. Nobody rushes out to block them all.",
                 f"Guard the space in front of goal first. A shot from thirty metres is one {us.name} can live with."],
                [finish(f"{fact(them, 'shots_for')}, but only {them.ratings['xg_for']['exact']:.1f} xG comes from them, "
                        f"and {fact(us, 'shots_against', False)}", us, them),
                 finish(f"{fact(us, 'shots_against')}, and {fact(them, 'shots_for', False)}, though those are worth only "
                        f"{them.ratings['xg_for']['exact']:.1f} xG", us, them)],
                [*support, (them, "xg_for")], Board(28, 30, 50, 2))
    if them.attack == "strong" and us.defence == "weak" and not careful:
        return (["Attack, but be ready to run back: once the ball is lost, everyone except the front line gets behind it at once.",
                 f"Never leave the back line alone. Keep {sitters} in front of it in every attack, close to {striker}.",
                 f"Leave {backs} at home for every attack, so that {name} find nobody missing when they break.",
                 f"Lose it, then slow it: the nearest man delays {name} while {wide} get back."],
                why, support, Board(28, 34, 52, 3))
    if them.attack == "strong" and us.defence == "weak":
        return ([f"Defend in two tight lines near your own box and accept less of the ball. Make {name} play in front of you.",
                 f"Keep {sitters} in front of {men.of('centre-backs') or 'the centre-backs'} all match, even when the ball is at the other end.",
                 f"Drop ten metres deeper than usual and close the middle. If {name} go anywhere, let it be the outside.",
                 f"Get eight players behind the ball before anyone goes to win it back from {name}.",
                 f"Pack the space around {striker}. {upper(backs)} stay close together and {wide} tuck in beside them.",
                 f"Cut the supply to {striker}: have {sitters} block the pass into the box while the rest hold their line."],
                why, support, Board(18, 30, 45, 1))
    if them.attack == "strong" and us.defence == "strong":
        return ([f"Keep the usual line. {us.name} defend well enough not to retreat, so stay together and make {name} find a way through.",
                 f"Trust the back line and help it early: have {sitters} drop in whenever {name} get near the box.",
                 f"Leave {striker} to {backs} and keep the rest in their places, so that one pass never opens the whole side.",
                 f"No need to follow {striker} around. Pass runners on from one defender to the next, and keep the line where it is."],
                why, support, Board(33, 33, 55, 3))
    if them.attack == "strong" and state == "favourite":
        return ([f"Guard against the quick attack: keep {sitters} behind the ball every time {us.name} go forward.",
                 f"When the ball is lost, the first job is to slow {name} down, not to win it straight back.",
                 f"Keep {backs} back and {striker} in sight whenever {us.name} attack.",
                 f"Send only one of {men.of(men.wide_job) or wide} forward at a time, so that {name} never find an open side."],
                why, support, Board(38, 38, 60, 3))
    if them.attack == "strong":
        ways = [f"{us.block}, no gaps between them, and patience. Let {name} have the ball where it can't hurt.",
                f"Defend the width of the box and little else. Keep {wide} home until the ball is safe.",
                f"Stay narrow and make {name} go round. Nobody leaves the line to chase {striker}, not even one of {men.of('centre-backs') or 'the centre-backs'}.",
                f"Close the middle with {sitters} and let {name} have the outside. {upper(backs)} deal with what comes in.",
                f"Hold {striker} up, don't dive in: one defender delays, the next one covers behind him."]
        if behind:
            ways.append(f"Put {sitters} on {behind}, and let {backs} worry only about {striker}.")
        return ways, why, support, Board(24, 28, 45, 1)
    if them.attack == "weak" and us.defence == "weak":
        return ([f"There is no need to drop off. Meet {name} around halfway and make them prove they can play through.",
                 f"Keep it simple at the back: {backs} clear first and build later. This attack needs help to score, so don't provide any.",
                 f"Stand up to {striker} early, well away from goal, and keep {sitters} close behind the ball.",
                 f"Defend forwards, not backwards: {backs} step up to {striker} instead of backing off into the box."],
                why, support, Board(40, 32, 55, 3))
    if them.attack == "weak" and (careful or state == "underdog"):
        return ([f"There is no need to camp on the edge of the box. Hold the line higher and keep {name} further out.",
                 f"Defend from halfway, stay close together, and don't give {name} cheap free-kicks near goal.",
                 f"Keep {backs} up near the midfield, and {striker} a long way from goal.",
                 f"Let {name} come to halfway, then have {sitters} close the pass into {striker}."],
                why, support, Board(42, 33, 58, 3))
    if them.attack == "weak":
        return ([f"Step up and squeeze. Hold the back line near halfway and try to win the ball in {them.whose} half.",
                 f"Leave only two or three back and crowd {name} high up the pitch.",
                 f"Win it back within a few seconds of losing it. If that fails, get into shape and shut {name} in again.",
                 f"Keep {backs} on the halfway line and {striker} penned in on the other side of it.",
                 f"Push {wide} up as soon as the ball is lost, so that {name} have no easy way out.",
                 f"Have {sitters} step in front of {striker} and cut off every pass out of {them.whose} half.",
                 f"Shut {name} in: everyone moves up ten metres, and {backs} deal with the long clearance."],
                why, support, Board(46, 34, 65, 5))
    if us.defence == "weak":
        return ([f"Bring the back line a few metres deeper and keep {wide} home until {name} are pinned in.",
                 f"No risky passes across your own box, and always one more defender around {striker} than {name} have there.",
                 f"Defend with one more than you need. If that costs {us.name} an attacker, accept it until the score says otherwise.",
                 f"Keep {sitters} close to {men.of('centre-backs') or 'the centre-backs'}, so that nobody has to face {striker} alone.",
                 f"Take the space behind away: {backs} start a little deeper, with {striker} always in front of them."],
                why, support, Board(28, 33, 52, 2))
    if us.defence == "strong":
        return ([f"Hold a normal line and be choosy about when to jump out. Let {name} make the mistake.",
                 f"Stay in shape and dare {name} to break it down. No one needs to take a risk to win the ball.",
                 f"Leave the back line as it is, with {backs} on {striker} and {sitters} covering in front.",
                 f"Wait for the bad pass. With {sitters} closing the middle, {name} have to try something harder.",
                 f"Defend with the usual men and the usual distances: {backs} never need to go looking for {striker}."],
                why, support, Board(36, 33, 58, 3))
    return ([f"Set up around halfway and go to the ball together or not at all. The gaps matter more than how much {name} have it.",
             f"Start in the middle third, and drop together once {name} get past the first line.",
             f"Block the pass through the middle first, with {sitters} between the ball and {striker}.",
             f"Meet {name} in midfield. Keep {backs} close enough to {sitters} that nobody can turn between them.",
             f"Wait around the centre circle, and step out when the pass goes to {behind or striker}.",
             f"Keep the side short from front to back. When one man goes to the ball, {wide} close up behind him."],
            why, support, Board(37, 34, 58, 3))


def block_shots(us, them):
    """For a side whose plan is to keep shots down."""
    men, striker = us.men, them.men.of("strikers") or f"{them.whose} front line"
    wide, backs, sitters = men.wide, men.called("centre-backs"), men.called("midfielders")
    return [f"Make every shot a hard one: {backs} stay on {striker}, and {wide} don't leave them until the ball is safe.",
            f"Keep a body between the ball and the goal at all times: {sitters} at the edge of the box, {backs} in the middle of it.",
            f"Block first, tackle second. Keep {wide} level with {men.of('centre-backs') or 'the centre-backs'} and give {striker} no clear sight of goal.",
            f"Count shots, not possession. {them.name} may have the ball, as long as {sitters} and {backs} are in the way of the finish."]


# ---------------------------------------------------------------- With the ball

def keep_shooting(us, them, key):
    """For a side whose plan is to use its own shots or chances, average as they are."""
    men, name = us.men, them.name
    striker, supply = men.of("strikers") or "the front line", men.of("wide men") or men.of(men.wide_job) or men.wide
    if key == "shots_for":
        return [f"End every attack with a shot. Bring {supply} close enough to {striker} to finish before {name} are back in numbers.",
                f"Don't pass up the shot. When the box opens, {us.name} take it, and {supply} follow in for the rebound.",
                f"Get the ball to {striker} quickly and shoot early: more shots are the plan, not more passes."]
    if key == "target_for":
        return [f"Make {them.whose} goalkeeper work. Get the ball to {striker} inside the box, and keep the shots low.",
                f"Shoot from where the goal is easy to hit: {supply} carry it into the box, {striker} in the middle.",
                f"Aim for the goalkeeper's corners, not the roof of the net, and send {supply} in after every shot at {name}."]
    return [f"Make the good attacks count: get {supply} up with {striker}, and wait for a chance close to goal.",
            f"Work the ball to {striker} near {them.whose} goal, with {supply} on either side of the pass.",
            f"Look for {striker} first and the long shot last. {us.name} need chances close to goal here."]



def with_the_ball(us, them, careful):
    men, recent, state, name = us.men, us.recent, situation(us, them), them.name
    wide, sitters, striker = men.wide, men.called("midfielders"), men.of("strikers") or "the front line"
    link_man, wide_men = men.of("behind the striker"), men.of("wide men")
    help_men = link_man or men.of("midfielders") or "two midfielders"
    supply = wide_men or men.of(men.wide_job) or wide
    space = f"the space behind {them.men.of(them.men.wide_job) or them.whose + ' back line'}"
    keys = end_keys(us, them, "attack")
    why, support = rests_on(us, them, keys)
    counted = COUNTERPART[us.attack_key]
    building = keys[0] in us.leads  # then the plan's own number decides, not a count of recent matches
    if building and us.agrees(keys[0]) and us.attack == "middling":
        return keep_shooting(us, them, keys[0]), why, support, Board(34, 46, 60, 4) if careful else Board(44, 42, 66, 5)
    if recent.harmless >= 3 and not careful and not building:
        return ([f"Turn down the early shot. One more pass, into {striker}, is worth more than three efforts from outside the box.",
                 f"Wait for the better shot: work it to {striker} inside the box instead of shooting on sight.",
                 f"Shoot less, and from closer. Have {sitters} look for a pass into the box before anything else."],
                with_count(us, them, f"in {recent.harmless} of the {us.span} {us.name} shot as often as an average side or more but had below-average chances",
                           them, counted),
                [f"{recent.harmless} of {recent.played} matches with enough shots and too little xG", (them, counted)], Board(42, 42, 58, 5))
    if recent.wasted >= 3 and us.attack != "weak" and not careful and not building:
        return ([f"Don't change the way in. Put an extra body beside {striker} for the rebound and keep making the same chances.",
                 f"Keep getting to the same places against {name}, and choose placement over power when the chance comes.",
                 "Trust the chances to come, and practise the finish: low, across the goalkeeper, one touch fewer.",
                 f"Keep the pressure on after a miss. Get two players following in every shot, because {name} can't clear them all.",
                 f"Stay with it if the first chance or two against {name} go begging. Tearing up the plan would be the bigger mistake.",
                 f"Keep feeding {striker} from the same areas, and have {supply} arrive for the second ball.",
                 f"Judge the attack by its chances, not by the score. {upper(striker)} should get the next ball too, whatever happened to the last."],
                with_count(us, them, f"{us.name} had good chances and wasted them in {recent.wasted} of the {us.span}", them, counted),
                [f"{recent.wasted} of {recent.played} matches with at least average xG and {FINISHING} or more goals fewer than that",
                 (them, counted)], Board(44, 44, 62, 6))
    if us.attack == "strong" and them.defence == "weak":
        return ([f"Go early and go often. Get five players into the last third and make {name} defend one attack after another.",
                 f"Play at a high tempo and look for the second goal against {name} as soon as the first goes in.",
                 f"Attack quickly after winning the ball, before {name} can get set.",
                 f"Get the ball to {striker} at the first chance, with {supply} running into {space}.",
                 f"Fill the box: {striker}, {help_men} and the far-side man all arrive for every ball in."],
                why, support, Board(50, 42, 70, 5))
    if us.attack == "strong" and them.defence == "strong":
        return ([f"Move the ball from side to side quickly and wait for {name} to shift too late. Don't force the pass through a crowd.",
                 f"Mix it up. If the way through to {striker} is shut, change sides or shoot when the box opens.",
                 f"Drag {name} about: {supply} hold the width until a gap opens for {striker}.",
                 f"Bring {help_men} into the space in front of {them.whose} back line and make a defender choose."],
                why, support, Board(46, 42, 80, 5))
    if us.attack == "strong":
        pair = men.of(men.wide_job) or wide
        ways = ([f"Get {striker} on the ball early and often, but send {wide} forward one at a time, never both.",
                 f"Play forward at the first good chance to. One of {pair} goes along, the other stays behind the ball.",
                 f"Keep {striker} close to goal and let {supply} bring the ball there, with {sitters} minding the space behind.",
                 f"Give {name} no time to settle: two passes, then into the last third, with four men left behind the ball."]
                if us.defence == "weak" else
                [f"Get {striker} on the ball early and often, and let one of {pair} join every attack.",
                 f"Play forward at the first good chance to, and have {sitters} follow the ball up, so that {name} have to defend it twice.",
                 f"Keep {striker} close to goal and let {supply} bring the ball there.",
                 f"Give {name} no time to settle: two passes, then into the last third.",
                 f"Ask {name} to defend the whole width: {wide} high, {striker} in the middle, and the ball moved quickly between them.",
                 f"Get {help_men} near {striker} as often as possible, because a crowd in the middle is harder for {name} to hold."])
        return (ways,
                why, support, Board(45, 42, 68, 5))
    if them.defence == "weak" and careful:
        return ([f"Attack seldom, but properly. With the cover in place, get {striker} and two runners into the box at once and make {name} deal with it.",
                 f"Wait for {name} to come out, then attack the space they leave with three runners around {striker}.",
                 f"When the ball is won, look for {space} first, with {striker} and two more breaking together.",
                 f"Send the first pass to {striker}, and have {help_men} close enough to take the second.",
                 f"Pick the moments: when {name} lose it upfield, {supply} go at once and the rest stay."],
                why, support, Board(30, 50, 55, 3))
    if them.defence == "weak" and us.attack == "weak":
        return ([f"Commit one more player forward than usual. If {us.name} are cautious here, they may not get a better invitation.",
                 f"Ask the question more often: get the ball in to {striker} early and see how {name} cope.",
                 f"Send {help_men} into the box in every attack, so that {striker} is never the only target." if men.front == 1 else
                 f"Send {help_men} into the box in every attack, so there are at least three players to aim at.",
                 f"Aim for {space}, and get {striker} to the ball before {name} turn round."],
                why, support, Board(44, 44, 62, 6))
    if them.defence == "weak":
        return ([f"Take defenders on and make {name} turn. Any attack that ends in a shot from inside the box is a good one.",
                 f"Test {name} in the first ten minutes and keep doing whatever unsettles them.",
                 f"Play into {striker} sooner than usual: it has not taken much to get chances against {name}.",
                 f"Run at them from both sides: {supply} attack {space}, {striker} waits in the middle." if men.front == 1 else
                 f"Run at them from both sides, with {supply} attacking {space}."],
                why, support, Board(46, 42, 68, 5))
    if careful and us.attack == "weak":
        outlet = men.of("strikers") or "one forward"
        return ([f"Choose three or four attacks to go all in on: ball up to {outlet}, {supply} running past, the rest holding.",
                 f"Attack less often and better: hold the ball until {help_men} can join {outlet} in the box, and don't waste it on hopeful shots.",
                 f"Go direct when it is on: up to {outlet}, a knock-down for {help_men}, and away before {name} are back.",
                 f"Leave {outlet} high for the first pass out, so that every ball {us.name} win can become an attack.",
                 f"Break in a small group: {outlet} to hold it, {supply} to run beyond, and nobody else until {name} are turned.",
                 f"Win the ball, look for {outlet}, and get out of your own half in two passes. If it isn't on, keep it and rest."],
                why, support, Board(34, 48, 58, 4))
    if them.defence == "strong":
        return ([f"Get up the pitch quickly before {name} are set; once they are, keep it and start again.",
                 f"Look for {space} and play into it early. Slow attacks will suit {name}.",
                 f"Take the shot when a clear one comes to {striker}: against {name} there may not be many.",
                 f"Get {help_men} closer to {striker}, because it will take more than one man to get through {name}."],
                why, support, Board(38, 48, 70, 4))
    if us.attack == "weak" and recent.blanks >= OFTEN and not building:
        return ([f"Put on {us.extra_forward}, or push a midfielder right up into the front line. The usual way has not been bringing goals.",
                 f"Change something in attack: {us.extra_forward}, or a midfielder told to stay in the box."],
                with_count(us, them, f"{us.name} failed to score in {recent.blanks} of the {us.span}", them, counted),
                [f"No goal in {recent.blanks} of {recent.played} matches", (them, counted)], Board(42, 46, 60, 5))
    if us.attack == "weak":
        return ([f"Get help to {striker} faster. {upper(help_men)} should reach the box whenever the ball goes wide.",
                 f"Get higher up before losing it: play forward to {striker} sooner and win throw-ins and corners there.",
                 f"Give {striker} more company against {name}, even at the cost of a pass or two in midfield.",
                 f"Bring {supply} inside, nearer to {striker}, when {us.name} have the ball in {them.whose} half."],
                why, support, Board(42, 42, 65, 5))
    if state == "underdog":
        return ([f"Make the first pass after winning the ball go forward to {striker}, and have two runners ready for it.",
                 f"Use the ball to rest as well as to attack: two or three calm minutes after every hard spell against {name}.",
                 f"Break in a small group: {striker}, {supply}, plus one midfielder. The others hold their places against {name}.",
                 f"Find {help_men} early. From there {us.name} can look for {space}.",
                 f"Take {name} on when they are stretched, straight after winning the ball, and look for {striker} first."],
                why, support, Board(32, 48, 60, 3))
    return ([f"Keep it, move it, and speed up only in the last third. Losing it in midfield is the likeliest way to give {name} a goal.",
             f"Overload one side, then switch to the other. Average defences such as {them.whose} are easiest to beat when they are moving.",
             f"Get {link_man or 'an extra player'} between {them.whose} midfield and defence, and look there first.",
             f"Draw {name} to one side with {sitters}, then play the long pass to the other, into {space}.",
             f"Keep {striker} up against the last defender and let {supply} carry the ball there.",
             f"Build through {sitters}, without hurry, until {name} leave a man free near the box."],
            why, support, Board(44, 42, 72, 5))


# ---------------------------------------------------------------- Corners and the first half

def corners(us, them, careful):
    """None when corners look ordinary for both."""
    lead = us.lead("corners_for", "corners_against") if {"corners_for", "corners_against"} <= set(them.ratings) else None
    attacking = corner_chance(us, them) and lead != "corners_against" or lead == "corners_for"
    defending = corner_chance(them, us) or lead == "corners_against"
    men, name = us.men, them.name
    backs, target = men.called("centre-backs"), them.men.of("centre-backs") or "their tallest players"
    if attacking and defending:
        return ([f"Expect corners at both ends. Send {backs} up for {us.whose}, and have them back at once for {them.whose}.",
                 f"Prepare both kinds: a rehearsed routine to attack with, and a marker each for {target} when {name} have one.",
                 f"Work on both boxes this week: one set routine of your own, and who stands where when {name} take theirs.",
                f"Win them and defend them: {backs} go up for every corner, and two men stay back for the break from {name}."],
                *rests_on(us, them, ("corners_for", "corners_for")), Board(46, 46, 42, 6))
    if attacking:
        why, support = rests_on(us, them, ("corners_for", "corners_against"))
        ways = [f"Rehearse two corner routines for {name}, one short and one to the near post.",
                f"Send {backs} up for every corner and keep two players on halfway.",
                f"When an attack against {name} stalls, play for the corner instead of turning back.",
                f"Treat every corner as a chance: {backs} attack the ball, one man waits at the edge of the box."]
        if us.is_("corners_for", "strong"):
            ways += [f"Vary the delivery. With this many corners, {name} will soon know the one that never changes.",
                     f"Leave a player on the edge of {them.whose} box for the clearance, so that one corner becomes two."]
        if them.is_("corners_against", "strong"):
            ways = [f"Corners against {name} are hard to come by, so prepare for the few: {backs} up, one rehearsed routine, no short ones.",
                    f"Keep playing for corners, and send {backs} up for each one. {name} give few away, so none may be wasted."]
        return ways, why, support, Board(50, 44, 40, 8) if them.is_("corners_against", "weak") else Board(48, 44, 42, 7)
    if defending:
        why, support = rests_on(us, them, ("corners_against", "corners_for"))
        if us.is_("corners_against", "weak"):
            return ([f"Clear it up the pitch or out for a throw before giving {name} a corner. When one comes, everyone is back.",
                     f"Spend time on defending {them.whose} corners: decide who takes {target}, and put a player on each post.",
                     f"Everyone back for {them.whose} corners: {backs} in the middle of the goal area, the rest man for man.",
                     f"Bring all eleven back when {name} have a corner. {upper(backs)} attack the ball, and nobody jogs out until it is clear.",
                     f"Practise the second ball as well: when {name} have a corner, keep {men.called('midfielders')} at the edge of the box for the clearance.",
                     f"Keep {men.wide} from giving corners away cheaply: show {name} back inside instead of blocking behind for one."],
                    why, support, Board(8, 20, 35, 0))
        if lead == "corners_against":
            return ([f"Keep the corners down: {men.wide} show {name} inside, and {backs} head clear up the pitch, not behind.",
                     f"Give {name} throw-ins, not corners. If one does come, {backs} go to {target} and one man stays up.",
                     f"Turn {name} away from the goal line early, so that {target} have little reason to come forward."],
                    why, support, Board(20, 40, 45, 1))
        return ([f"Pick the markers for {target} before kick-off and leave one player up to keep {name} honest.",
                 f"Don't let one {name} corner become three: attack the first ball and push out together.",
                 f"Give {backs} the middle of the box at {them.whose} corners, and leave {men.of('strikers') if men.front == 1 and men.players else 'one forward'} up for the clearance.",
                 f"Settle it on the training ground: who picks up {target}, who takes the near post, who stays up."],
                why, support, Board(10, 45, 38, 1))
    return None


def half_time_counts(one, did, count, other, did_too, count_too):
    """"X were behind at half-time in 5 of their last 10 matches, and Y led at the break in 2 of theirs", in both orders."""
    def said(first, action, number, second, action_too, number_too):
        where = "theirs" if first.span == second.span else f"their {second.span}"
        return finish(f"{first.name} {action} in {number or 'none'} of their {first.span}, and {second.name} {action_too} in "
                      f"{number_too or 'none'} of {where}", first, second)
    return [said(one, did, count, other, did_too, count_too), said(other, did_too, count_too, one, did, count)]


def first_half(us, them, careful):
    ours, theirs, name = us.recent, them.recent, them.name
    wide, striker = us.men.wide, us.men.of("strikers") or "the front line"
    trailed = f"Behind at half-time: {us.name} in {ours.behind} of {ours.halves} matches, {name} in {theirs.behind} of {theirs.halves}"
    why = half_time_counts(us, "were behind at half-time", ours.behind, them, "led at the break", theirs.led)
    if us.lead("first_half_for") and "first_half_for" in them.ratings:
        why, support = rests_on(us, them, ("first_half_for", "first_half_for"))
        if careful:
            return ([f"Attack in the first quarter of an hour, while {name} are still settling, then drop back into shape.",
                     f"Put the strongest front line out from the start and look for {striker} early. The careful part comes after that.",
                     f"Use the opening spell: one of {us.men.of(us.men.wide_job) or wide} goes forward each time, and the first ball is for {striker}.",
                     f"Take the early chances to attack {name}, with {us.men.called('midfielders')} behind the ball in case it breaks down."],
                    why, support, Board(36, 42, 60, 4))
        return ([f"Go for the early goal. Put the strongest front line out from the start against {name} instead of saving anyone.",
                 f"Set the pace straight from kick-off, with {us.men.one_wide(0)} up to support {striker}.",
                 f"Make the opening half-hour count: ball to {striker}, men forward, and one extra player back while {name} are fresh."],
                why, support, Board(46, 42, 66, 5))
    if ours.behind >= OFTEN and not careful:
        return (["Go forward from the start, but keep an extra player back at every attack until the first half-hour is done.",
                 f"Concentrate at the back in the opening spell. The plan is to attack, and an early goal for {name} would spoil it.",
                 f"Attack with a safety net early on: {wide} take turns, and nobody loses the ball in front of his own box."],
                why, f"{trailed}. {name} ahead: {theirs.led}", Board(42, 42, 60, 4))
    if ours.behind >= OFTEN:
        return ([f"Play the first twenty minutes safely: long clearances up to {striker} if needed, no risks near your own goal.",
                 f"Treat reaching half-time level with {name} as a job in itself. Nothing clever in the opening spell.",
                 f"Start with the more careful of the two likely midfields and change it later if {name} allow it."],
                why, f"{trailed}. {name} ahead: {theirs.led}", Board(26, 32, 50, 2))
    if theirs.behind >= OFTEN and us.approach in STARTS_FAST:
        return ([f"Start fast. Put {name} under pressure in the first quarter of an hour, before they settle.",
                 f"Win the first ten minutes: get the ball up to {striker} from kick-off and make {name} defend at once."],
                half_time_counts(them, "were behind at half-time", theirs.behind, us, "led at the break", ours.led),
                f"{trailed}. {us.name} ahead: {ours.led}", Board(50, 40, 68, 6))
    if them.is_("first_half_for", "strong") and them.attack != "weak" and them.goals != "few" and "first_half_for" in us.ratings:
        return ([f"Weather the start. Slow every restart down and don't give {name} an early goal to sit on.",
                 f"Take the speed out of the opening half-hour; that is when {name} need watching.",
                 f"Keep the first half-hour dull, with {us.men.called('midfielders')} holding position and no hurry over any restart."],
                *rests_on(us, them, ("first_half_for", "first_half_for")), Board(28, 32, 52, 2))
    if us.is_("first_half_for", "strong") and us.approach in STARTS_FAST:
        rival = "first_half_for" if "first_half_for" in them.ratings else None
        if rival:
            return ([f"Go for the early goal. Put the strongest front line out from the start against {name} instead of saving anyone.",
                     f"Set the pace straight from kick-off, with {us.men.one_wide(0)} up to support {striker}."],
                    *rests_on(us, them, ("first_half_for", rival)), Board(48, 42, 68, 6))
    return None


# ---------------------------------------------------------------- After half-time

def after_half_time(us, them, careful):
    men, name = us.men, them.name
    if not {"second_half_for", "second_half_against"} <= set(us.ratings) & set(them.ratings):
        return second_half_counts(us, them)
    leaky, finishers = us.is_("second_half_against", "weak"), them.is_("second_half_for", "strong")
    state, striker = situation(us, them), men.of("strikers") or "the front line"
    sitters, wide = men.called("midfielders"), men.wide
    push, hold = rests_on(us, them, ("second_half_for", "second_half_against")), rests_on(us, them, ("second_half_against", "second_half_for"))
    lead = us.lead("second_half_for", "second_half_against")
    if lead == "second_half_for" and not them.is_("second_half_against", "weak"):
        return after_break_attack(us, them, careful, finishers), *push, Board(36, 42, 60, 4) if careful else Board(42, 42, 62, 5)
    if lead == "second_half_against" and not leaky:
        return after_break_defence(us, them), *hold, Board(32, 36, 56, 3) if finishers else Board(38, 38, 58, 4)
    if finishers and leaky and lead != "second_half_for":
        return (["Have two changes ready before the hour, in midfield and out wide, and make them while it is still level.",
                 f"Plan for the last half-hour: fresh legs in place of {sitters} by minute 60, and a deeper line against {name} for the last twenty.",
                 f"Slow the game down after the break. Every stoppage and every calm spell on the ball takes time from {name}.",
                 f"Swap one of the midfielders by the hour and keep {wide} back from then on."], *hold, Board(24, 30, 48, 2))
    if us.is_("second_half_for", "strong") and them.is_("second_half_against", "weak"):
        return (["Bring the first attacking change on around minute 55 and keep the pressure up; this is the half to win it in.",
                 f"Raise the tempo straight after the restart and make {name} hold out for forty-five minutes.",
                 f"Save something for this: a second forward to join {striker} on the hour could matter more than one from the start.",
                 f"Move {wide} up after the break and keep asking {name} the same question."], *push, Board(48, 42, 68, 6))
    if them.is_("second_half_against", "weak") and careful:
        return ([f"If it is still close with half an hour left, that is the moment to add a forward beside {striker}. Not before.",
                 f"Save a fresh forward for the last half-hour, when {name} are worth running at.",
                 f"Let the match reach the hour, then send {men.one_wide(0)} up with {striker} and go at {name}.",
                 f"Keep one attacking change back for minute 65 and use it even if {name} are ahead."], *push, Board(36, 42, 60, 4))
    if them.is_("second_half_against", "weak"):
        return ([f"Put on {us.extra_forward} with half an hour left if it is level. {name} are worth testing then.",
                 f"Don't settle after the break. {name} are still there to be scored against.",
                 f"Use the bench to add pace against {name}, not to protect what you have.",
                 f"Give {striker} fresh company by the hour and keep the ball near {them.whose} box.",
                 f"Restart as if it were 0-0: {wide} high, {striker} on the last defender, and {name} never allowed out for long."],
                *push, Board(44, 44, 66, 5))
    if finishers and (them.attack == "weak" or them.goals == "few"):
        if careful:
            return ([f"Stay as organised after the break as before it. This is when {name} have done well.",
                     f"Keep the shape for the whole second half. {name} have been a better side in it than their chances today suggest.",
                     f"Hold {sitters} in place until the end, because {name} have done well late."], *hold, Board(36, 34, 58, 3))
        return ([f"Keep the pressure on after the break, with one midfielder holding behind it. This is when {name} have done well.",
                 f"Don't let the level drop after the break, which is when {name} have done well. Keep going for the next goal.",
                 f"Stay on top in the second half: a fresh man in midfield by the hour, and {striker} still high."], *hold, Board(42, 36, 62, 4))
    if finishers and state == "favourite":
        return ([f"Don't ease off after the break. Keep two midfielders behind the ball at all times, because {name} can still score.",
                 f"Bring on a fresh holding midfielder around the hour, so that going for more doesn't open the door to {name}.",
                 f"Keep {men.called('centre-backs')} home in the second half, even for a goal that would settle it, because {name} can still score."],
                *hold, Board(38, 38, 60, 4))
    if finishers:
        return ([f"Have two changes ready before the hour. If {name} are on top after the break, act at once.",
                 "Come out for the second half in a tight shape and get through the first fifteen minutes before opening up.",
                 f"Keep a fresh forward for the last half-hour: if {name} push up, there will be room behind them.",
                 f"Bring on fresh legs for {sitters} around the hour, not after {name} have scored.",
                 f"Take the first ten minutes after the restart as seriously as kick-off, with {wide} back and {striker} up alone." if men.front == 1 else
                 f"Take the first ten minutes after the restart as seriously as kick-off, with {wide} back.",
                 f"Get to the hour as you are, then replace {striker} with fresh legs to chase what {name} leave behind."],
                *hold, Board(30, 32, 52, 2))
    if leaky:
        return ([f"Refresh the midfield by the hour, even if it is going well against {name}.",
                 f"Take fewer risks after the break than before it, and keep an extra midfielder near {sitters} for the last half-hour.",
                 f"Use the first two changes on defensive legs unless the score against {name} demands otherwise.",
                 f"Hold {wide} back from the hour on, and let {striker} do the running up front."], *hold, Board(30, 33, 52, 3))
    if us.is_("second_half_for", "strong") or us.best == "second_half_for" and us.asset.level == "middling":
        return after_break_attack(us, them, careful, finishers), *push, Board(42, 42, 62, 5)
    if us.is_("second_half_against", "strong") or us.best == "second_half_against" and us.asset.level == "middling":
        return after_break_defence(us, them), *hold, Board(38, 38, 58, 4)
    if us.is_("second_half_for", "weak"):
        return ([f"Don't leave it late. If it is level with {name} after an hour, make the attacking change then, not in the last ten minutes.",
                 f"Try something new at half-time if it isn't working, such as a second man beside {striker}.",
                 f"Give {striker} a new partner by the hour, before {name} have settled for what they have."], *push, Board(44, 44, 64, 5))
    if them.is_("second_half_for", "weak"):
        return ([f"Be brave with the changes. {name} are less likely than most to punish it in the second half.",
                 f"Push a defender into midfield for the last half-hour if a goal is needed against {name}.",
                 f"Free {men.one_wide(1)} to join {striker} after the break; {name} are less likely than most to make {us.name} pay."],
                *hold, Board(44, 42, 64, 5))
    ways = ([f"Stay with the team that started for an hour unless {name} are clearly on top.",
             "Make like-for-like changes and keep the shape. The second half has been balanced enough not to need a gamble.",
             f"Change the men, not the plan: fresh legs for {supply_of(men)} around minute 65, everyone else as before."]
            if state != "underdog" else
            ["Keep the same shape into the last half-hour, then send on one fresh forward to run at tired defenders.",
             f"Get to the hour in touch with {name}, then use two changes together to lift the pace.",
             f"Replace {striker} around minute 65, so that {name} have to start again with a new problem."])
    return ways, *push, Board(38, 38, 58, 4)


def after_break_attack(us, them, careful, finishers):
    """For a side that builds on its goals after half-time."""
    men, name = us.men, them.name
    striker, wide = men.of("strikers") or "the front line", men.wide
    ways = [f"Level at the break is fine. Add a forward to {striker} for the last twenty-five minutes and go for {name} then.",
            f"Hold back one attacking change for the last half-hour, and use it to push {name} back.",
            f"Come out after the break looking for a goal, and make {name} deal with two fresh forwards by minute 65.",
            f"Raise the risk after the break: one of {men.of(men.wide_job) or wide} higher, and fresh legs near {striker} on the hour."]
    if not careful:
        ways.append(f"Make the second half the busy one: {wide} higher, {striker} closer to goal, {name} kept in their half.")
    if finishers:  # they score then too, so somebody has to stay
        ways = [f"Go for it after the break, but keep {men.called('midfielders')} behind the ball: {name} score then as well.",
                f"Bring on a forward beside {striker} on the hour, and leave two men in midfield for what {name} send back.",
                f"Attack in the second half with one of {men.of(men.wide_job) or wide} at a time, because {name} are strong then too."]
    return ways


def after_break_defence(us, them):
    """For a side that builds on what it concedes after half-time."""
    men, name = us.men, them.name
    striker, sitters = men.of("strikers") or "the front line", men.called("midfielders")
    ways = [f"Keep the back line and {sitters} together until the end, and make any changes further forward.",
            f"Leave the defence alone at half-time and freshen up the men around {striker}.",
            f"Trust the back line after the break and use a fresh forward to ask {name} something new.",
            f"Stay patient. With {men.called('centre-backs')} still in place, {us.name} can let {name} take the risks."]
    if us.is_("second_half_against", "strong"):
        ways.append(f"Spend the changes on attack, because the defence can stay as it is against {name}.")
    return ways


def supply_of(men):
    return men.of("wide men") or men.of("behind the striker") or "the wide players"


def second_half_counts(us, them):
    """Without half-time scores for the whole league, only the recent matches can be counted."""
    ours, theirs = us.recent, them.recent
    facts = [f"{side.name} scored {recent.after_for} and conceded {recent.after_against} after half-time in {whose} {side.span}"
             for side, recent, whose in ((us, ours, "the"), (them, theirs, "their"))]
    return ([f"Stay with the team that started for an hour unless {them.name} are clearly on top.",
             "Make like-for-like changes and keep the shape. Nothing in the numbers asks for a gamble."],
            [finish(f"{facts[0]}, and {facts[1]}", us, them)],
            f"Before half-time: {us.name} {ours.before_for} scored, {ours.before_against} conceded; "
            f"{them.name} {theirs.before_for} scored, {theirs.before_against} conceded", Board(38, 38, 58, 4))


# Five phases are always there. Corners or the first half may join them, but not both.
PHASES = [("Without the ball", without_the_ball), ("With the ball", with_the_ball), ("Corners", corners), ("First half", first_half),
          ("After half-time", after_half_time), ("If ahead", if_ahead), ("If behind", if_behind)]
OPEN_PLAY = {"Without the ball", "With the ball", "First half", "After half-time"}
