"""The points of a plan that are about what works for the team itself.

Every team gets one: a league strength if it has one, else its own best number,
called average or low as it is, after how its goals and wins have come. A side that isn't
the favourite also gets its results against clearly stronger sides, if it has any (see assets.py).
"""
from footy.assets import COUNTERPART, DOING, MATCH_NUMBERS, NOW, clearly_stronger, score_line, stood_out
from footy.gameplan_words import BEST, OURS, RESULTS
from footy.people import in_words
from footy.postmortem import CLEAR_GAP, has, result
from footy.report import WEAK_SAMPLE
from footy.ratings import in_league, level, name_league_once, ordinal
from footy.reasons import SAYING, amount, fact, link, overruled, shape, upper
from footy.side import situation

MIN_WINS = 3   # before what they had in common is worth telling
AIM_GAP = 0.2   # between the two usual numbers, as a share of ours, before "nearer this than that" says anything
CLEAN_SHEETS = 3   # in the last ten, before a plan starts from them
GOING = {   # what was better in the wins -> a title
    "xg_for": "more chances", "xg_against": "fewer chances allowed", "shots_for": "more shots", "shots_against": "fewer shots allowed",
    "target_for": "more shots on target", "target_against": "fewer shots on target allowed", "corners_for": "more corners",
    "corners_against": "fewer corners conceded"}
SHOWN = 2   # results told in the text; the evidence has all of them
RULE = "Clearly above: a third of the league or more, on chances made minus allowed until then"


def own_points(us, them, found):
    """What the plan starts from. found: the points the ratings gave already, one of which may be about a strength of ours.

    With a league strength, that comes first, then results against stronger sides. Without one, how the team's
    goals and wins came, then those results, then its best measure.
    """
    strong = [entry for entry in found if level(us.ratings[entry["measures"][0]]) == "strong"]
    strong.sort(key=lambda entry: entry["basis"] != OURS)  # stable: the strongest first within each kind
    outsider = situation(us, them) == "underdog"
    results = [results_point(us, them)] if us.upsets.taken and (outsider or stronger_now(us, them)) else []
    if strong:
        return [{**strong[0], "basis": OURS}, *(results or (came_from(us, them) if outsider else []))]
    if us.asset.level == "strong":
        return [strength_point(us, them), *(results or (came_from(us, them) if outsider else []))]
    points = [*came_from(us, them), *results, best_point(us, them)]
    if us.asset.level == "weak":
        little, text = f"{us.name} have little to build on", points[0]["text"]
        joined = ", but they" if points[0]["basis"] == RESULTS else ". They"
        points[0]["text"] = f"{little}{joined}{text[len(us.name):]}" if text.startswith(f"{us.name} ") else f"{little}. {text}"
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


def what_we_do(us):
    """(place in the league, "1.1 goals a match") for our best number."""
    rating, (_, unit, _) = us.ratings[us.asset.key], SAYING[us.asset.key]
    unit = unit.replace(" after half-time", "").replace(" before half-time", "")  # the sentence says when
    return f"{ordinal(rating['rank'])} of {rating['of']}", f"{amount(us, us.asset.key)} {unit} a match"


def numbers(us, them, their_key, against):
    mixed = us.league != them.league
    return f"{us.show(us.asset.key, mixed)}; {them.show(their_key, mixed) if their_key else against}"


def strength_point(us, them):
    key, doing, league = us.asset.key, DOING[us.asset.key], in_league(us.league)
    (place, number), (against, their_key) = what_we_do(us), meets(us, them)
    titles = [f"Build on {doing}", f"Use the strength: {doing}", f"A strength to lean on: {doing}"]
    joined = link(1, shape(them, their_key)) if their_key else "and"
    low = against[0].lower() + against[1:] if against.startswith("The forecast") else against
    ways = [f"{us.name} {SAYING[key][0]} {amount(us, key)} {SAYING[key][1]} a match, {place} in {league}, {joined} {low}.",
            f"One thing {us.name} do well is {doing}: {number}, {place} in {league}. {against}.",
            f"{upper(doing)} is a strength of {us.name}, who are {place} in {league} with {number}. {against}."]
    doubt = "" if us.agrees(key) else " The forecast doubts that it will show as much in this match."
    return point(us, them, us.choose(titles, them, "own title"), us.choose(ways, them, "own") + aim(us, key, them, their_key) + doubt,
                 numbers(us, them, their_key, against), OURS, [key] + ([their_key] if their_key else []), us.team["rated"])


def best_point(us, them):
    """The best number of a team without a league strength, called average or low as it is."""
    key, grade = us.asset
    doing, what, league = DOING[key], SAYING[key][2], in_league(us.league)
    (place, number), (against, their_key) = what_we_do(us), meets(us, them)
    word = "average" if grade == "middling" else "low"
    ways = [f"The best measure {us.name} have is {what}: {number}, {place} in {league}, which is {word}. {against}.",
            f"{us.name} rank highest for {what}, {'an average' if word == 'average' else 'a low'} {place} in {league} with {number}. {against}.",
            f"{us.name} are {place} in {league} for {what}, with {number}: {word}, but nothing of theirs ranks higher. {against}."]
    text, evidence = us.choose(ways, them, "own"), numbers(us, them, their_key, against)
    if grade == "middling":
        text += aim(us, key, them, their_key)
    faced = us.upsets.faced
    if situation(us, them) == "underdog" and faced > 1 and not us.upsets.taken:
        lost = {2: "both matches"}.get(faced, f"all {faced} matches")
        text += f" {us.name} lost {lost} against sides rated clearly above them{'' if faced >= WEAK_SAMPLE else f' (only {faced}, so weak evidence)'}."
    return point(us, them, us.choose([f"Their best measure: {doing}", f"What they do best: {doing}", f"Their highest rank: {doing}"], them, "own title"),
                 text, evidence, BEST, [key] + ([their_key] if their_key else []), us.team["rated"])


# ---------------------------------------------------------------- How the goals and wins came

def came_from(us, them):
    """[one point] on what the wins had in common and when the goals came, or [] if neither says anything. History, not a cause."""
    wins, usual, recent = us.upsets.wins, us.upsets.usual, us.recent
    shared = stood_out(wins, usual) if len(wins) >= MIN_WINS else None
    count, text, evidence = len(wins), [], []
    if shared:
        key, times, _ = shared
        in_all = f"all {count}" if times == count else f"{times} of the {count}"
        few = "" if count >= WEAK_SAMPLE else f" (only {count}, so weak evidence)"
        said, average = better(key), f"{usual[key][0]:.1f}"
        text.append(us.choose([f"{us.name} have won {count} matches, and in {in_all} they {said} than usual ({average}){few}.",
                               f"In {in_all} matches {us.name} have won, they {said} than their average of {average}{few}.",
                               f"{us.name} {said} than usual ({average}) in {in_all} wins{few}."], them, "wins"))
        evidence.append(f"{upper(SAYING[key][1])} {'made' if key.endswith('_for') else 'allowed'} in the wins, latest first: "
                        + ", ".join(f"{shown(key, row[key])} ({row['opponent']})" for row in reversed(wins)))
    late = us.scores_late and us.asset.key != "second_half_for"  # if it is, another point says so
    if late or us.scores_late and us.best and not shared:
        text.append(f"{upper(us.late_share)} goals in the {us.span} came after half-time.")
        evidence.append(f"Goals in the {us.span}: {recent.before_for} before half-time, {recent.after_for} after")
    elif not shared and recent.shut_out >= CLEAN_SHEETS:
        text.append(f"{us.name} kept {recent.shut_out} clean sheets in the {us.span}.")
        evidence.append(f"Matches without conceding in the {us.span}: {recent.shut_out}")
    if not text:
        return []
    key = shared[0] if shared else "second_half_for" if us.scores_late else us.defence_key
    text.append(can_they_again(us, them, key))
    their_key = COUNTERPART[key]
    if their_key in them.ratings:
        evidence.append(them.show(their_key, us.league != them.league))
    else:
        evidence.append(f"{us.name} against {them.name}: {us.percent} to win")
    titles = (["Get to the break, then go", "The goals come late", "Late goals are the way"] if len(text) > 1 and us.scores_late and not shared else
              [f"How the wins came: {GOING[shared[0]]}", f"What the wins had in common: {GOING[shared[0]]}"] if shared else
              ["Start with a clean sheet", "Keep it at nil first"])
    return [point(us, them, us.choose(titles, them, "came title"), " ".join(text), ". ".join(evidence), RESULTS, [],
                  count if shared else recent.played)]


def can_they_again(us, them, key):
    """What the opponent's matching number says about doing it again."""
    their_key = COUNTERPART[key]
    if their_key not in them.ratings:
        return f"{them.name} are the next side to try it on."
    strong = shape(them, their_key) == 1 or their_key == them.attack_key and them.goals == "many"
    low = fact(them, their_key)
    ends = (["so it takes patience and one good spell", "so there won't be many openings to waste", "so every opening counts"] if key.endswith("_for") else
            ["so this is the hardest place to do it", "so it will take all eleven", "so the whole side has to help"]) if strong else \
           ["so there is a way to do it again", "so it can be done here too", "so that is worth aiming for again", "so nothing rules out more of the same"]
    return us.choose([f"{upper(low)}, {end}." for end in ends], them, "again")


def better(key):
    return MATCH_NUMBERS[key].format("more" if key.endswith("_for") else "less" if key.startswith("xg") else "fewer")


def shown(key, value):
    return f"{value:.1f}" if key.startswith("xg") else f"{value:.0f}" if value else "no"


# ---------------------------------------------------------------- Results against stronger sides

def results_point(us, them):
    """Who, when, what score, and what the team did better than in its normal match. History, not a cause."""
    upsets, taken = us.upsets, us.upsets.taken
    won, count, faced = sum(result(row) == "W" for row in taken), len(taken), upsets.faced
    told = sorted(taken, key=lambda row: (result(row) == "W", row["date"]), reverse=True)[:SHOWN]  # wins first, then the latest
    listed = in_words([f"{'the' if count == 1 else 'a'} {score_line(row)}" for row in told])
    of = f"{count} of {faced} matches" if count < faced else "their only match" if faced == 1 else "both matches" if faced == 2 else f"all {faced} matches"
    more = f": {listed}" if count <= SHOWN else f", including {listed}"
    few = "" if count >= WEAK_SAMPLE else " (one match, so weak evidence)" if count == 1 else f" (only {count}, so weak evidence)"
    above = f"sides rated clearly above them, as {them.name} are now" if stronger_now(us, them) else "sides rated clearly above them"
    ways = [f"{us.name} took points from {of} against {above}{more}{few}.", f"Against {above}, {us.name} avoided defeat in {of}{more}{few}.",
            f"{us.name} got something from {of} against {above}{more}{few}."]
    text = [us.choose(ways, them, "results"), *what_was_better(upsets)]
    if not stronger_now(us, them):
        text.append(us.choose([f"{them.name} are favourites here too.", f"This time {them.name} are the favourites.",
                               f"{them.name} are expected to win this one as well."], them, "today"))
    return point(us, them, us.choose(["They have done it before", "Results against stronger sides", "Points off better sides"], them, "results title"),
                 " ".join(text), f"{'; '.join(score_line(row) + sent_off(row) for row in reversed(taken))}. {RULE}. Won {won}, drawn {count - won}, "
                 f"lost {faced - count}. {compared_today(us, them)}", RESULTS, [], count)


def sent_off(row):
    return f" ({row['opponent']} had a man sent off)" if (row["reds_against"] or 0) > (row["reds_for"] or 0) else ""


def what_was_better(upsets):
    """[a sentence], or [] if nothing was better than usual: a worse number is no advice."""
    taken, found = upsets.taken, stood_out(upsets.taken, upsets.usual)
    if found:
        key, times, _ = found
        usual = f"{upsets.usual[key][0]:.1f}"
        if len(taken) == 1:
            return [f"They {MATCH_NUMBERS[key].format(shown(key, taken[0][key]))} that day, against {usual} in their average match."]
        of = "both" if times == len(taken) == 2 else f"all {times}" if times == len(taken) else f"{times} of the {len(taken)}"
        return [f"In {of} they {better(key)} than in their average match ({usual})."]
    if len(taken) == 1 and has(taken[0], "xg_for", "xg_against"):
        ours, theirs = round(taken[0]["xg_for"], 1), round(taken[0]["xg_against"], 1)
        if round(theirs - ours, 1) >= CLEAR_GAP:
            return [f"They were outplayed that day, {theirs:.1f} xG to {ours:.1f}, and still {'won' if result(taken[0]) == 'W' else 'took a point'}."]
    return []


def stronger_now(us, them):
    """Is this opponent clearly stronger by the same rule, as the league stands today?"""
    return us.league == them.league and clearly_stronger(us.team.get("ranks_by_day", {}).get(NOW, {}), us.name, them.name)


def compared_today(us, them):
    ranks = us.team.get("ranks_by_day", {}).get(NOW, {})
    if us.league == them.league and us.name in ranks and them.name in ranks:
        return f"Now: {them.name} {ordinal(ranks[them.name][0])}, {us.name} {ordinal(ranks[us.name][0])} of {ranks[us.name][1]}"
    return f"{us.name} against {them.name}: {us.percent} to win"
