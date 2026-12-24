"""The points of a plan that are about what works for the team itself.

Every team gets one: a league strength if it has one, else its own best number,
called average or low as it is. A side that isn't the favourite also gets its
results against clearly stronger sides, if it has any (see assets.py).
"""
from footy.assets import COUNTERPART, DOING, MATCH_NUMBERS, NOW, clearly_stronger, score_line, stood_out
from footy.gameplan_words import BEST, OURS, RESULTS
from footy.people import in_words
from footy.postmortem import result
from footy.report import WEAK_SAMPLE
from footy.ratings import in_league, level, name_league_once, ordinal
from footy.reasons import SAYING, amount, fact, link, overruled, shape, upper
from footy.side import situation

MIN_WINS = 3   # before what they had in common is worth telling
AIM_GAP = 0.2   # between the two usual numbers, as a share of ours, before "nearer this than that" says anything
SHOWN = 2   # results told in the text; the evidence has all of them
RULE = "Clearly above: a third of the league or more, on chances made minus allowed before that match"


def own_points(us, them, found):
    """What to build on, then the results. found: the points the ratings gave already, one of which may be about a strength of ours."""
    strong = [entry for entry in found if level(us.ratings[entry["measures"][0]]) == "strong"]
    strong.sort(key=lambda entry: entry["basis"] != OURS)  # stable: the strongest first within each kind
    points = [{**strong[0], "basis": OURS}] if strong else [asset_point(us, them)]
    if us.upsets.taken and (situation(us, them) == "underdog" or stronger_now(us, them)):
        points.append(results_point(us, them))
    elif situation(us, them) == "underdog" and len(us.upsets.wins) >= MIN_WINS and stood_out(us.upsets.wins, us.upsets.usual):
        points.append(wins_point(us, them))
    return points


def point(us, them, title, text, evidence, basis, measures, sample):
    return {"title": title, "text": name_league_once(text, us.league, them.league), "evidence": evidence, "basis": basis,
            "sample": sample, "measures": measures, "score": 0.2, "slot": ("own", basis)}


def meets(us, them):
    """(sentence on what our best number runs into, their rating or None)."""
    key, their_key = us.asset.key, COUNTERPART.get(us.asset.key)
    if their_key in them.ratings:
        plain = not overruled(them, their_key) and SAYING[key][1] == SAYING[their_key][1]
        return upper(fact(them, their_key, not plain)), their_key
    return f"{them.name} were behind at half-time in {them.recent.behind or 'none'} of their {them.span}", None


def aim(us, key, them, their_key):
    """What a good day would look like: the match ending nearer our usual number than theirs."""
    if not their_key or overruled(us, key) or overruled(them, their_key):
        return ""
    ours, theirs = us.ratings[key]["exact"], them.ratings[their_key]["exact"]
    if (ours - theirs) * (1 if key.endswith("_for") else -1) < AIM_GAP * ours:
        return " " + us.choose([f"{them.name} are the sort of side to use that against.", f"Against {them.name} it should count.",
                                f"It is worth trying on {them.name}."], them, "use") if shape(them, their_key) < 1 else ""
    numbers = f"{ours:.1f} than {theirs:.1f}"
    return " " + us.choose([f"If this one ends nearer {numbers}, the plan is working.", f"The aim is a match nearer {numbers}.",
                            f"A match that ends nearer {numbers} would suit {us.name}.",
                            f"Whether it ends nearer {numbers} is a fair test of the plan."], them, "aim")


def asset_point(us, them):
    key, grade = us.asset
    rating, doing, league = us.ratings[key], DOING[key], in_league(us.league)
    place = f"{ordinal(rating['rank'])} of {rating['of']}"
    verb, unit, what = SAYING[key]
    number = f"{amount(us, key)} {unit} a match"
    bare = number.replace(" after half-time", "").replace(" before half-time", "")  # where the sentence has said it already
    against, their_key = meets(us, them)
    target = aim(us, key, them, their_key) if grade != "weak" else ""
    lost = ""
    if grade == "strong":
        titles = [f"Build on {doing}", f"Use the strength: {doing}", f"A strength to lean on: {doing}"]
        joined = link(1, shape(them, their_key)) if their_key else "and"
        low = against[0].lower() + against[1:] if against.startswith("The forecast") else against
        ways = [f"{us.name} {verb} {number}, {place} in {league}, {joined} {low}.",
                f"One thing {us.name} do well is {doing}: {bare}, {place} in {league}. {against}.",
                f"{upper(doing)} is a strength of {us.name}, who are {place} in {league} with {bare}. {against}."]
        if not us.agrees(key):
            lost = " The forecast doubts that it will show as much in this match."
    else:
        average = grade == "middling"
        titles = ([f"What they do best: {doing}", f"Start from {doing}", f"The base: {doing}"] if average else
                  ["Little to build on", "No real strength to lean on"])
        word = "average" if average else "low"
        ways = ([f"{us.name} are not in the top third of {league} for any number used for advice here. Their best measure is {what}: {bare}, "
                 f"{place} and so {word}. {against}.",
                 f"Nothing {us.name} do ranks in the top third of {league}, but {doing} comes closest: {bare}, {place}, which is {word}. {against}.",
                 f"{upper(doing)} is where {us.name} rank highest: {bare}, {place} in {league}. That is {word}, so no more than a base to start from. {against}.",
                 f"There is no top-third number to lean on. {us.name} come closest with {what}, {place} in {league} ({bare}), an {word} rank. {against}."]
                if average else
                [f"The numbers show nothing {us.name} do better than most. Their best measure is {what}, and that is {word} too: {bare}, {place} in "
                 f"{league}. {against}.",
                 f"It would be wrong to invent a strength here. The best rank {us.name} have is {place} in {league}, "
                 f"for {what} ({bare}), and that is {word}. {against}."])
        faced = us.upsets.faced
        if situation(us, them) == "underdog" and faced and not us.upsets.taken:
            played = {1: "the one match", 2: "both matches"}.get(faced, f"all {faced} matches")
            lost = (f" {us.name} lost {played} against sides rated clearly above them, so there is no result to copy."
                    f"{how_weak(us, them, faced)}")
    evidence = us.show(key, us.league != them.league)
    if their_key:
        evidence += f"; {them.show(their_key, us.league != them.league)}"
    else:
        evidence += f"; {against}"
    if lost and "result to copy" in lost:
        evidence += f". {RULE}"
    return point(us, them, us.choose(titles, them, "own title"), us.choose(ways, them, "own") + target + lost, evidence,
                 OURS if grade == "strong" else BEST, [key] + ([their_key] if their_key else []), us.team["rated"])


def results_point(us, them):
    """Who, when, what score, and what was different from the team's normal match. History, not a cause."""
    upsets, taken = us.upsets, us.upsets.taken
    wins = [row for row in taken if result(row) == "W"]
    # Wins first, then the latest.
    shown = sorted(taken, key=lambda row: (result(row) == "W", row["date"]), reverse=True)[:SHOWN]
    listed = in_words([f"{'the' if len(taken) == 1 else 'a'} {score_line(row)}" for row in shown])
    count, faced = len(taken), upsets.faced
    of = f"{count} of {faced} matches" if count < faced else "their only match" if faced == 1 else f"all {faced} matches"
    more = f": {listed}" if count <= SHOWN else f", including {listed}"
    ways = [f"{us.name} took points from {of} against sides rated clearly above them{more}.",
            f"Against sides rated clearly above them, {us.name} avoided defeat in {of}{more}.",
            f"{us.name} have not always lost to better sides: they took something from {of} against teams rated clearly above them{more}."]
    return point(us, them, us.choose(["They have done it before", "Results against stronger sides", "What this season has shown"], them, "results title"),
                 f"{us.choose(ways, them, 'results')} {what_was_different(us, upsets)}{how_weak(us, them, count)} {today(us, them)}",
                 f"{'; '.join(score_line(row) + sent_off(row) for row in reversed(taken))}. {RULE}. Won {len(wins)}, drawn {count - len(wins)}, "
                 f"lost {faced - count}. {compared_today(us, them)}", RESULTS, [], count)


def how_weak(us, them, matches):
    if matches >= WEAK_SAMPLE:
        return ""
    number = "one match is" if matches == 1 else f"{matches} matches are"
    return " " + us.choose([f"That is weak evidence: {number} not much to go on.", f"But {number} weak evidence.",
                            f"Mind that {number} only weak evidence.",
                            f"Still, {number} weak evidence for anything."], them, "weak")


def wins_point(us, them):
    """What a team's wins had in common, for a side with nothing to show against stronger ones. History, not a cause."""
    wins, usual = us.upsets.wins, us.upsets.usual
    key, times, way = stood_out(wins, usual)
    count, last = len(wins), wins[-1]
    all_ = f"all {count}" if times == count else f"{times} of the {count}"
    said = MATCH_NUMBERS[key].format("more" if way > 0 else "less" if key.startswith("xg") else "fewer")
    average = f"{usual[key][0]:.1f}"
    ways = [f"{us.name} have won {count} matches, the latest {score_line(last)}. In {all_} they {said} than in their average match ({average}).",
            f"Look at the {count} wins, most recently {score_line(last)}: in {all_}, {us.name} {said} than their usual {average}.",
            f"{us.name} {said} than usual ({average}) in {all_} matches they have won, the last of them {score_line(last)}."]
    hint = us.choose([f"A clue for {them.name}, not a recipe.", f"That doesn't prove it would work on {them.name}.",
                      f"{them.name} are a harder test, so take it as a hint."], them, "hint")
    listed = "; ".join(f"{score_line(row)}, {MATCH_NUMBERS[key].format(f'{row[key]:.1f}' if key.startswith('xg') else f'{row[key]:.0f}')}"
                       for row in reversed(wins))
    return point(us, them, us.choose(["What the wins had in common", "How the wins came", "The wins as a guide"], them, "wins title"),
                 f"{us.choose(ways, them, 'wins')}{how_weak(us, them, count)} {hint}", f"{listed}. {us.name} against {them.name}: {us.percent} to win",
                 RESULTS, [], count)


def sent_off(row):
    return f" ({row['opponent']} had a man sent off)" if (row["reds_against"] or 0) > (row["reds_for"] or 0) else ""


def what_was_different(us, upsets):
    found = stood_out(upsets.taken, upsets.usual)
    if not upsets.usual:
        return "The files have only the scores of those matches."
    if not found:
        return ("Nothing in the numbers of that match was far from their normal one." if len(upsets.taken) == 1 else
                "The numbers of those matches have nothing clear in common.")
    key, times, way = found
    usual = f"{upsets.usual[key][0]:.1f}"
    if len(upsets.taken) == 1:
        value = upsets.taken[0][key]
        said = MATCH_NUMBERS[key].format(f"{value:.1f}" if key.startswith("xg") else f"{value:.0f}" if value else "no")
        return f"What stood out that day: they {said}, against {usual} in their average match."
    of = f"both" if times == len(upsets.taken) == 2 else f"all {times}" if times == len(upsets.taken) else f"{times} of the {len(upsets.taken)}"
    said = MATCH_NUMBERS[key].format("more" if way > 0 else "less" if key.startswith("xg") else "fewer")
    return f"What {of} had in common: they {said} than in their average match ({usual})."


def stronger_now(us, them):
    """Is this opponent clearly stronger by the same rule, as the league stands today?"""
    return us.league == them.league and clearly_stronger(us.team.get("ranks_by_day", {}).get(NOW, {}), us.name, them.name)


def compared_today(us, them):
    ranks = us.team.get("ranks_by_day", {}).get(NOW, {})
    if us.league == them.league and us.name in ranks and them.name in ranks:
        return f"Now: {them.name} {ordinal(ranks[them.name][0])}, {us.name} {ordinal(ranks[us.name][0])} of {ranks[us.name][1]}"
    return f"{us.name} against {them.name}: {us.percent} to win"


def today(us, them):
    """What the results have to do with this opponent, and what they don't show."""
    if stronger_now(us, them):
        return us.choose([f"{them.name} are rated clearly above them as well.", f"By the same rule, {them.name} are another such side.",
                          f"{them.name} belong in that group too."], them, "today")
    return us.choose([f"The forecast makes {them.name} favourites here too.", f"{them.name} are favourites as well, on the forecast.",
                      f"This time {them.name} are the side expected to win."], them, "today")
