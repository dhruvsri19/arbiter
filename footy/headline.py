"""One sentence per match: the sharpest thing we found, and what it meets on the other side.

A headline is a finding about one team joined to one about the other, such as
"X keep losing leads" and "Y score most of their goals late". Like the teasers,
the most striking pair wins unless other matches already use it.
"""
from zlib import crc32

from footy.approach import CLOSE_GAME, FAVOURITE, STARTS_FAST, loses_leads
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
        yield "level", 0.5, f"and the forecast can hardly separate them from {name}"
        yield "as likely", 0.5, f"and {name} are about as likely to win as they are"


def pairs(us, them):
    """Headlines that need no trouble: the two best or worst parts of the teams meeting."""
    same = us.league == them.league
    if loses_leads(us.recent) and loses_leads(them.recent):
        yield "neither holds", 4, f"Neither {us.name} nor {them.name} have been good at holding a half-time lead"
    if min(us.recent.blanks, them.recent.blanks) >= 4:
        yield "both blank", 4, f"Goals have been hard to find for {us.name} and {them.name} alike"
    if min(us.recent.behind, them.recent.behind) >= 4:
        yield "both slow", 3.5, f"{us.name} and {them.name} both keep going in behind at half-time, so somebody has to start better"
    if us.is_("second_half_for", "strong") and them.is_("second_half_against", "weak"):
        yield "second half", 2.5, f"The second half could suit {us.name}: they score plenty in it, and {them.name} let plenty in"
    if us.is_("corners_for", "strong") and them.is_("corners_against", "weak"):
        yield "corners", 2, f"Corners may matter here: {us.name} win a lot of them, and {them.name} give a lot away"
    streak = 0
    for row in reversed(us.team["rows"]):
        if result(row) != "W":
            break
        streak += 1
    if streak >= 3:
        yield "streak", 2.5, f"{us.name} have won {streak} in a row, and {them.name} have to be the ones to stop them"
    attack, defence = best_at(us, "attack"), best_at(them, "defence", same)
    if attack and defence:
        yield "strength meets strength", 4.5, f"{attack}, but {defence}"
    if us.attack == "weak" and them.defence == "strong" and level(them.ratings[them.defence_key]) == "strong":
        yield "wall", 1.5, f"{us.name} have struggled for chances, and now they meet one of the harder defences to open up"
    if attack and us.win - them.win >= 0.5:
        yield "long odds", 3, f"{attack}, and {them.name} have to find a way to live with that"
    if us.win - them.win >= 0.5:
        yield "outsider", 1, f"{them.name} need their best night of the season, and {us.name} need to avoid a bad one"
    if abs(us.win - them.win) < FAVOURITE:
        yield "level", 0, f"{us.name} and {them.name} are so close that one good idea could decide it"
    if us.win - them.win >= FAVOURITE:
        yield "plain", -2, f"{us.name} should have the edge, but {them.name} have enough about them to make it awkward"


def write_headline(home, away, used, teaser=""):
    """The headline for one match. used counts the parts of earlier ones."""
    found = []
    for us, them in ((home, away), (away, home)):
        for kind, theme, striking, clause in troubles(them):
            for reply, fit, answer in replies(theme, us, them):
                found.append((striking + fit, [("sentence", clause), ("kind", kind), ("reply", reply)], f"{clause}, {answer}."))
        for kind, striking, text in pairs(us, them):
            found.append((striking, [("kind", kind), ("reply", kind)], f"{text}."))
    fitting = [option for option in found if len(option[2]) <= LONGEST] or [min(found, key=lambda option: len(option[2]))]

    def cost(option):
        striking, parts, text = option
        repeats = sum({"sentence": 4, "kind": 0.4, "reply": 0.4}[part[0]] * used[("headline", *part)] for part in parts)
        return repeats - striking, crc32(text.encode())

    _, parts, text = min(fitting, key=cost)
    used.update(("headline", *part) for part in parts)
    return text[0].upper() + text[1:]
