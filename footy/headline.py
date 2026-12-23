"""One sentence per match: the sharpest thing we found, and what it meets on the other side.

A headline is a finding about one team joined to one about the other, such as
"X keep losing leads" and "Y score most of their goals late". Like the teasers,
the most striking pair wins unless other matches already use it.
"""
from zlib import crc32

from footy.approach import CLOSE_GAME, FAVOURITE, LEVEL, STARTS_FAST, gap, loses_leads
from footy.postmortem import RECENT, has, points, result
from footy.ratings import in_league, level

LONGEST = 110


def nobody(rating, more, league, name, same_league):
    """"nobody in La Liga creates more than Betis", for the best three; None for the rest."""
    where = "" if same_league else f" in {in_league(league)}"
    count = rating["rank"] - 1
    if count > 2:
        return None
    subject = ["nobody", "only one side", "only two sides"][count]
    verb = more if count < 2 else more.replace("creates", "create").replace("allows", "allow").replace("scores", "score").replace("concedes", "concede")
    return f"{subject}{where} {verb} than {name}"


def verb_for(key):
    return {"xg_for": "creates more", "goals_for": "scores more", "xg_against": "allows less", "goals_against": "concedes less"}[key]


def worst_at(side, end):
    """The opposite of best_at, or None."""
    key = side.attack_key if end == "attack" else side.defence_key
    rating = side.ratings[key]
    if getattr(side, end) != "weak" or rating["below"] > 1:
        return None
    verb = {"xg_for": "creates less", "goals_for": "scores less", "xg_against": "allows more", "goals_against": "concedes more"}[key]
    return f"{['nobody', 'only one side'][rating['below']]} in {in_league(side.league)} {verb} than {side.name}"


def best_at(side, end, same_league=False):
    """Praise for one end of the pitch, only where rank and forecast agree that it is strong."""
    key = side.attack_key if end == "attack" else side.defence_key
    if getattr(side, end) != "strong" or level(side.ratings[key]) != "strong":
        return None
    return nobody(side.ratings[key], verb_for(key), side.league, side.name, same_league)


def troubles(them):
    """(kind, theme, how striking, clause) for what has gone wrong lately."""
    recent, name = them.recent, them.name
    rows = them.team["rows"][-RECENT:]
    of = f"{recent.played}"
    for row in rows[-6:]:
        if has(row, "half_for", "half_against") and row["half_for"] - row["half_against"] >= 2 and result(row) != "W":
            where = "at home to" if row["venue"] == "H" else "at"
            yield ("big lead lost", "late", 5,
                   f"{name} let a {row['half_for']:.0f}-{row['half_against']:.0f} half-time lead slip {where} {row['opponent']}")
        if row["goals_against"] - row["goals_for"] >= 4:
            yield "heavy defeat", "defence", 4, f"{name} let in {row['goals_against']:.0f} against {row['opponent']}"
    if loses_leads(recent):
        won = f"only {recent.kept}" if recent.kept else "none"
        yield "leads", "late", 3, f"{name} have led at half-time {'twice' if recent.led == 2 else f'{recent.led} times'} lately and won {won}"
    twice = sum(has(row, "half_against") and row["goals_against"] - row["half_against"] >= 2 for row in rows)
    if twice >= 4:
        yield "second halves", "late", twice / 2, f"{name} have let in two or more after the break in {twice} of their last {of}"
    if recent.behind >= 4:
        yield "slow starts", "early", recent.behind / 2, f"{name} have trailed at half-time in {recent.behind} of their last {of}"
    if recent.open >= 5:
        yield "open defence", "defence", recent.open / 2, f"{name} have given up a lot of chances in {recent.open} of their last {of}"
    if recent.blanks >= 4:
        yield "blanks", "scoring", recent.blanks / 2, f"{name} have failed to score in {recent.blanks} of their last {of}"
    if recent.unrewarded >= 3:
        yield "better side", "finishing", recent.unrewarded / 1.5, f"{name} have been the better side {recent.unrewarded} times lately without winning"
    if len(rows) >= 5 and points(rows[-5:]) <= 3 and not any(result(row) == "W" for row in rows[-5:]):
        yield "winless", "run", 3, f"{name} have no win in five"
    for end, theme in (("defence", "defence"), ("attack", "scoring")):
        if worst_at(them, end):
            yield f"worst {end}", theme, 3.5, worst_at(them, end)


def replies(theme, us, them):
    """(id, how good, clause) about the other side, true and to the point for this theme."""
    name = us.name
    favourite, outsider = us.win - them.win >= FAVOURITE, them.win - us.win >= FAVOURITE
    if theme == "late" and us.is_("second_half_for", "strong"):
        yield "late goals", 2, f"and {name} do much of their damage after half-time" if us.recent.after_for > us.recent.before_for \
            else f"and {name} are strong after the break"
    if theme == "late" and not favourite:
        yield "stay close", 1, f"so {name} have a reason to stay close"
        yield "in touch", 1, f"so {name} should never feel out of it"
    if theme == "early" and us.is_("first_half_for", "strong"):
        yield "early goals", 2, f"and {name} are among the better sides before the break"
    if theme == "early":
        yield "first goal", 0.5, f"so the first goal could be a big one for {name}"
        if us.approach in STARTS_FAST:
            yield "fast start", 1, f"and {name} have every reason to start fast"
    if theme in ("defence", "late", "early", "run"):
        praise = best_at(us, "attack")
        if praise:
            yield "best attack", 2, f"and {praise}"
        elif us.attack == "weak" and theme == "defence":
            yield "both weak", 1.5, f"but {name} have found goals hard to come by"
    if theme == "defence" and us.recent.blanks >= 4:
        yield "blanks too", 2.5, f"but {name} have failed to score in {us.recent.blanks} of their last {us.recent.played}"
    if theme in ("scoring", "finishing", "run"):
        praise = best_at(us, "defence")
        if praise:
            yield "best defence", 2, f"and {praise}"
    if theme == "scoring" and us.expected + them.expected < CLOSE_GAME and us.attack != "weak":
        yield "one goal", 1, f"so one goal might be enough for {name}"
    if theme == "finishing" and not favourite:
        yield "ride it", 1, f"and {name} need that to last one more match"
    if outsider:
        yield "still favourites", 1, f"yet they are still favourites to beat {name}"
        yield "still expected", 1, f"but should still have a little too much for {name}" if them.win - us.win < 0.3 \
            else f"but it would still be a surprise if {name} won"
    if favourite:
        yield "and favourites", 0.5, f"and {name} come into this as favourites"
        yield "expect to win", 0.5, f"so {name} will expect to win this"
        if us.win - them.win >= 0.3:
            yield "firmly", 0.6, f"and the forecast is firmly with {name}"
        if us.win - them.win >= 0.3 and us.attack != "weak":
            yield "wrong side", 0.5, f"and {name} are a hard side to put that right against"
    if not favourite and not outsider:
        if gap(us, them) <= LEVEL:
            yield "level", 0.5, f"and the forecast can hardly separate them from {name}"
            yield "as likely", 0.5, f"and {name} are about as likely to win as they are"
        elif us.win > them.win:
            yield "slightly ahead", 0.5, f"and {name} are slight favourites"
        else:
            yield "slightly behind", 0.5, f"but they are still slight favourites against {name}"


def per_match(side, key):
    return f"{side.ratings[key]['exact']:.1f}"


def pairs(us, them):
    """(kind, how striking, sentence) for headlines about both teams at once. Each states a fact."""
    ours, theirs, same = us.recent, them.recent, us.league == them.league
    recent, other = us.team["rows"][-RECENT:], them.team["rows"][-RECENT:]
    # "in 5 of their last 10, and Slovan in 6" would read as 6 of 10 when we have fewer of their matches.
    count = "" if theirs.played == ours.played else f" of their last {theirs.played}"
    attack, defence = best_at(us, "attack"), best_at(them, "defence", same)
    if attack and defence:
        yield "strength meets strength", 4.5, f"{attack}, but {defence}"
    if loses_leads(ours) and loses_leads(theirs):
        yield "neither holds", 4, (f"{us.name} have held {ours.kept} of {ours.led} half-time leads lately, "
                                   f"and {them.name} only {theirs.kept} of {theirs.led}")
    if min(ours.blanks, theirs.blanks) >= 4:
        yield "both blank", 4, f"{us.name} failed to score in {ours.blanks} of their last {ours.played}, and {them.name} in {theirs.blanks}{count}"
    if min(ours.behind, theirs.behind) >= 4:
        yield "both slow", 3.5, (f"{us.name} have been behind at half-time in {ours.behind} of their last {ours.played}, "
                                 f"and {them.name} in {theirs.behind}{count}")
    if us.is_("second_half_for", "strong") and them.is_("second_half_against", "weak"):
        yield "second half", 2.5, (f"{us.name} score {per_match(us, 'second_half_for')} a match after the break, "
                                   f"and {them.name} let in {per_match(them, 'second_half_against')}")
    if us.is_("corners_for", "strong") and them.is_("corners_against", "weak"):
        yield "corners", 2, (f"{us.name} win {per_match(us, 'corners_for')} corners a match and {them.name} concede "
                             f"{per_match(them, 'corners_against')}, so corners could decide it")
    if us.attack == "weak" and them.defence == "strong" and {"xg_for"} <= set(us.ratings) and {"xg_against"} <= set(them.ratings):
        yield "wall", 1.5, (f"{us.name} create {per_match(us, 'xg_for')} xG a match, and {them.name} allow only "
                            f"{per_match(them, 'xg_against')}")
    streak = next((i for i, row in enumerate(reversed(us.team["rows"])) if result(row) != "W"), len(us.team["rows"]))
    if streak >= 3:
        yield "streak", 2.5, f"{us.name} have won {streak} in a row, and {them.name} have to be the ones to stop them"
    if us.win - them.win >= 0.5:
        wins = sum(result(row) == "W" for row in recent)
        yield "long odds", 3, f"{them.name} have {'an' if them.percent in ('8%', '11%', '18%') else 'a'} {them.percent} chance on paper, and {us.name} have won {wins} of their last {ours.played}"
    if ours.shut_out >= 4 and them.goals != "many":
        yield "clean sheets", 1.5, f"{us.name} have kept {ours.shut_out} clean sheets in their last {ours.played}, so {them.name} may have to wait"
    # Always available, so that no match needs a headline without a fact.
    scored, let_in = sum(row["goals_for"] for row in recent), sum(row["goals_against"] for row in other)
    link = f"but {them.name} have let in only" if let_in <= theirs.played else f"and {them.name} have let in"
    yield "goals", (scored + let_in) / 20 - 1, f"{us.name} have scored {scored:.0f} in their last {ours.played}, {link} {let_in:.0f}{count and count.replace(' of ', ' in ')}"


def write_headline(home, away, used, teaser=""):
    """The headline for one match. used counts the parts of earlier ones."""
    found = []
    for us, them in ((home, away), (away, home)):
        for kind, theme, striking, clause in troubles(them):
            for reply, fit, answer in replies(theme, us, them):
                found.append((striking + fit, [("kind", kind), ("reply", reply)], f"{clause}, {answer}."))
        for kind, striking, text in pairs(us, them):
            found.append((striking, [("kind", kind), ("reply", kind)], f"{text}."))
    for _, parts, text in found:  # each half of a headline is a fact of its own, not to be told twice
        parts += [("sentence", half) for half in text.rstrip(".").split(", ")]
    fitting = [option for option in found if len(option[2]) <= LONGEST] or [min(found, key=lambda option: len(option[2]))]

    def cost(option):
        striking, parts, text = option
        repeats = sum({"sentence": 20, "kind": 0.4, "reply": 0.4}[part[0]] * used[("headline", *part)] for part in parts)
        return repeats - striking, crc32(text.encode())

    _, parts, text = min(fitting, key=cost)
    used.update(("headline", *part) for part in parts)
    return text[0].upper() + text[1:]
