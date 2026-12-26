"""Why an instruction makes sense: one sentence that joins a fact about each team.

Every main instruction rests on one number of our own and the opponent's number
that meets it. The sentences are built from the same parts in several ways, and
Side.choose() takes the one the page has used least.
"""
from footy.ratings import level, name_league_once, ordinal, in_league, standing

# rating -> (verb, unit, what is measured)
SAYING = {
    "xg_for": ("create", "xG", "chances created"), "xg_against": ("allow", "xG", "chances allowed"),
    "goals_for": ("score", "goals", "goals scored"), "goals_against": ("concede", "goals", "goals conceded"),
    "shots_for": ("take", "shots", "shots taken"), "shots_against": ("allow", "shots", "shots allowed"),
    "target_for": ("have", "shots on target", "shots on target"), "target_against": ("allow", "shots on target", "shots on target allowed"),
    "corners_for": ("win", "corners", "corners won"), "corners_against": ("concede", "corners", "corners conceded"),
    "first_half_for": ("score", "goals before half-time", "goals before half-time"),
    "second_half_for": ("score", "goals after half-time", "goals after half-time"),
    "second_half_against": ("concede", "goals after half-time", "goals conceded after half-time"),
}


def amount(side, key):
    return f"{side.ratings[key]['exact']:.1f}"


def overruled(side, key):
    """Does the forecast for this match say something else than the team's rank?"""
    return key == side.attack_key and side.attack != level(side.ratings[key]) \
        or key == side.defence_key and side.defence != level(side.ratings[key])


def shape(side, key):
    """1 for a strength, -1 for a weakness, 0 between: as the rest of the page sees it."""
    word = side.attack if key == side.attack_key else side.defence if key == side.defence_key else level(side.ratings[key])
    return {"strong": 1, "middling": 0, "weak": -1}[word]


def rank(side, key):
    """The rank in words. A team's best number is called that, but never a strength when it is none."""
    rating = side.ratings[key]
    if key == side.best:
        words = ("an average", "but") if side.asset.level == "middling" else ("only", "but still")
        return f"{words[0]} {ordinal(rating['rank'])} of {rating['of']} in {in_league(side.league)} {words[1]} their best measure"
    return standing(rating, side.league)


def fact(side, key, unit=True, forecast=True, best=True):
    """"Leeds allow 1.1 xG a match, the best in the Premier League", or what the forecast says instead."""
    if forecast and overruled(side, key):
        return (f"the forecast gives {side.name} {side.expected:.1f} goals" if key == side.attack_key else
                f"the forecast has {side.name} conceding {side.expected_against:.1f} goals")
    verb, what, _ = SAYING[key]
    return f"{side.name} {verb} {amount(side, key)}{f' {what} a match' if unit else ''}, {rank(side, key) if best else standing(side.ratings[key], side.league)}"


def link(first, second):
    """"but" where the second fact pulls the other way from the first."""
    return "but" if first * second > 0 else "and"


def upper(text):
    return text[0].upper() + text[1:]


def both(us, our_key, them, their_key):
    """Ways to say how our number meets theirs, as full sentences."""
    if overruled(us, our_key) and overruled(them, their_key):  # both would quote the same forecast, so our own record comes first
        return [finish(f"{fact(us, our_key, forecast=False)}, but {fact(them, their_key)}", us, them),
                finish(f"{fact(them, their_key)}, although {fact(us, our_key, forecast=False)}", us, them)]
    if our_key == their_key:  # both teams on the same number, so it is named once
        what = SAYING[our_key][1]
        return [finish(way, us, them) for way in (
            f"{fact(us, our_key)}, and {fact(them, their_key, False)}", f"{fact(them, their_key)}, and {fact(us, our_key, False)}",
            f"{us.name} average {amount(us, our_key)} {what} ({rank(us, our_key)}), {them.name} {amount(them, their_key)} ({rank(them, their_key)})")]
    if our_key in us.leads and us.doubted(our_key) and not overruled(them, their_key):  # the plan builds on it, the forecast doubts it
        doubt = (f"the forecast gives them only {us.expected:.1f} goals" if our_key.endswith("_for") else
                 f"the forecast has them conceding {us.expected_against:.1f} goals")
        ours = fact(us, our_key, forecast=False, best=False)  # "but their best measure, but the forecast" would be one "but" too many
        return [finish(f"{ours}, but {doubt}, and {fact(them, their_key)}", us, them),
                finish(f"{fact(them, their_key)}, and {ours}, but {doubt}", us, them)]
    if our_key in us.leads and overruled(us, our_key):  # the forecast is kinder than the rank: both are said, and neither as a doubt
        return [finish(f"{fact(us, our_key, forecast=False)}, and {fact(us, our_key)}, and {fact(them, their_key)}", us, them),
                finish(f"{fact(them, their_key)}, and {fact(us, our_key, forecast=False)}, and {fact(us, our_key)}", us, them)]
    joined = link(shape(us, our_key), shape(them, their_key))
    same = SAYING[our_key][1] == SAYING[their_key][1]
    plain = not overruled(us, our_key) and not overruled(them, their_key)
    short = same and plain
    ways = [f"{fact(us, our_key)}, {joined} {fact(them, their_key, not short)}",
            f"{fact(them, their_key)}, {joined} {fact(us, our_key, not short)}"]
    if short:
        attack, defence = ((us, our_key), (them, their_key)) if our_key.endswith("_for") else ((them, their_key), (us, our_key))
        a, d = attack[0], defence[0]
        makes, unit, made = SAYING[attack[1]]
        allows, _, allowed = SAYING[defence[1]]
        ways += [f"{a.whose} {amount(*attack)} {unit} a match, {rank(*attack)}, meet the {amount(*defence)} that {d.name} {allows}, {rank(*defence)}",
                 f"{d.name} usually {allows} {amount(*defence)} {unit}, {rank(*defence)}; {a.name} usually {makes} {amount(*attack)}, {rank(*attack)}"]
        if us.best != our_key and them.best != their_key:
            ways += [f"For {made}, {a.name} are {rank(*attack)} ({amount(*attack)} a match); for {allowed}, {d.name} are {rank(*defence)} ({amount(*defence)})",
                     f"An average match brings {a.name} {amount(*attack)} {unit} ({rank(*attack)}), and {d.name} {allows} {amount(*defence)} ({rank(*defence)})"]
        for side, key, (other, their) in ((*attack, defence), (*defence, attack)):
            if side.best == key:
                place = f"{ordinal(side.ratings[key]['rank'])} of {side.ratings[key]['of']} in {in_league(side.league)}"
                what = SAYING[key][2]
                grade = "average" if side.asset.level == "middling" else "low"
                ways += [f"{side.name} have no better measure than {what}, {grade} as it is ({amount(side, key)} a match, {place}), "
                         f"{link(shape(side, key), shape(other, their))} {fact(other, their, False)}"]
    return [finish(way, us, them) for way in ways]


def with_count(us, them, sentence, side, key):
    """A count from recent matches, joined to a number of the other team."""
    if key not in side.ratings:
        return [finish(sentence, us, them)]
    other = fact(side, key)
    return [finish(f"{sentence}, and {other}", us, them), finish(f"{other}, and {sentence}", us, them)]


def finish(text, us, them):
    return f"{upper(name_league_once(text, us.league, them.league))}."
