"""One sentence per match: the sharpest thing we found, and what it meets on the other side.

A headline is a finding about one team joined to one about the other, such as
"X keep losing leads" and "Y score most of their goals late". Like the teasers,
the most striking pair wins unless other matches already use it.
"""
from zlib import crc32

from footy.approach import CLOSE_GAME, FAVOURITE, LEVEL, STARTS_FAST, gap, loses_leads
from footy.pack import with_full_names
from footy.postmortem import RECENT, has, points, result
from footy.ratings import in_league, level

LONGEST = 110
PREFER_QUESTION = 45
MAX_QUESTION = 60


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
    """(kind, theme, how striking, clause, score or None) for what has gone wrong lately."""
    recent, name = them.recent, them.name
    rows = them.team["rows"][-RECENT:]
    of = f"{recent.played}"
    for row in rows[-6:]:
        if has(row, "half_for", "half_against") and row["half_for"] - row["half_against"] >= 2 and result(row) != "W":
            where = "at home to" if row["venue"] == "H" else "at"
            yield ("big lead lost", "late", 5,
                   f"{name} let a {row['half_for']:.0f}-{row['half_against']:.0f} half-time lead slip {where} {row['opponent']}", None)
        if row["goals_against"] - row["goals_for"] >= 4:
            score = f"{row['goals_for']:.0f}-{row['goals_against']:.0f}"
            yield "heavy defeat", "defence", 4, f"{name} let in {row['goals_against']:.0f} against {row['opponent']}", score
    if loses_leads(recent):
        won = f"only {recent.kept}" if recent.kept else "none"
        yield "leads", "late", 3, f"{name} have led at half-time {'twice' if recent.led == 2 else f'{recent.led} times'} lately and won {won}", None
    twice = sum(has(row, "half_against") and row["goals_against"] - row["half_against"] >= 2 for row in rows)
    if twice >= 4:
        yield "second halves", "late", twice / 2, f"{name} have let in two or more after the break in {twice} of their last {of}", None
    if recent.behind >= 4:
        yield "slow starts", "early", recent.behind / 2, f"{name} have trailed at half-time in {recent.behind} of their last {of}", None
    if recent.open >= 5:
        yield "open defence", "defence", recent.open / 2, f"{name} have given up a lot of chances in {recent.open} of their last {of}", None
    if recent.blanks >= 4:
        yield "blanks", "scoring", recent.blanks / 2, f"{name} have failed to score in {recent.blanks} of their last {of}", None
    if recent.unrewarded >= 3:
        yield "better side", "finishing", recent.unrewarded / 1.5, f"{name} have been the better side {recent.unrewarded} times lately without winning", None
    if len(rows) >= 5 and points(rows[-5:]) <= 3 and not any(result(row) == "W" for row in rows[-5:]):
        yield "winless", "run", 3, f"{name} have no win in five", None
    for end, theme in (("defence", "defence"), ("attack", "scoring")):
        if worst_at(them, end):
            yield f"worst {end}", theme, 3.5, worst_at(them, end), None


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


def _them_fav(us, them):
    return them.win - us.win >= FAVOURITE


def _them_out(us, them):
    return us.win - them.win >= FAVOURITE


def _us_fav(us, them):
    return us.win - them.win >= FAVOURITE


def _us_strong_attack(us, them):
    return us.attack == "strong"


def _them_tight(us, them):
    return them.defence == "strong"


def _them_leaky(us, them):
    return them.defence == "weak"


# The hook on a match card, by the finding behind its headline. As in pairs() and
# replies(), "them" is the side the finding is about; in pairs() it is the opponent.
# A template with a condition is only used where it is fair, such as for a favourite.
QUESTIONS = {
    "big lead lost": [
        "Is any lead safe with {them}?",
        "Can {them} hold their nerve?",
        "Will {them} close out a lead?",
        "Have {them} learned to see it out?",
        "Can {us} punish {them} late?",
    ],
    "heavy defeat": [
        "Will {us} smell blood?",
        "What does a {score} do to a team?",
        "How do {them} bounce back?",
        "Was that hammering just a blip?",
        (_them_fav, "Have {them} got over that hammering?"),
        (_us_strong_attack, "Can {them} handle {us}?"),
    ],
    "leads": [
        "Can {them} hold a lead this time?",
        "Do {them} fade after the break?",
        "Can {them} finish the job?",
        "Will {them} drop more points?",
        (_them_fav, "Can {them} keep control?"),
        (lambda us, them: not _us_fav(us, them), "Can {us} stay in it late?"),
    ],
    "second halves": [
        "What happens to {them} after half-time?",
        "Can {them} survive the second half?",
        "Will {them} fold late on?",
        "Can {them} hold out for ninety?",
        (_us_strong_attack, "How late will {us} leave it?"),
        (_them_fav, "Are {them} vulnerable late?"),
    ],
    "slow starts": [
        "Can {them} survive the first half?",
        (_them_fav, "Are {them} there for the taking?"),
        "Will {them} start on time?",
        "Another slow start for {them}?",
        "Can {them} keep it level early?",
        (_us_strong_attack, "Will {us} strike early?"),
    ],
    "open defence": [
        "Can {them} keep the back door shut?",
        "Will {them} tighten up?",
        "How many chances will {them} allow?",
        "Can {them} stop the bleeding?",
        (_us_strong_attack, "Will {us} tear {them} open?"),
        (_them_fav, "How long can {them} live dangerously?"),
    ],
    "blanks": [
        "Where will {them} find a goal?",
        "Can {them} find the net?",
        "Will {them} draw another blank?",
        "Have {them} forgotten how to score?",
        (_them_fav, "Can {them} break through?"),
        (_them_out, "Do {them} have a goal in them?"),
    ],
    "better side": [
        "Will {them} get what they earn?",
        "When does the luck turn for {them}?",
        "Can {them} make it count this time?",
        "How long can {them} stay unlucky?",
        (_them_fav, "Will {them} take their chances?"),
    ],
    "winless": [
        "Can {them} stop the slide?",
        "Is this where {them} turn it round?",
        "How long does this rut last?",
        "Have {them} got a win in them?",
        (_them_fav, "Are {them} wobbling?"),
        (_them_out, "Can {them} ambush {us}?"),
    ],
    "worst defence": [
        "Can {them} keep the back door shut?",
        "Can {them} plug the gaps?",
        "Can {them} hold {us} out?",
        "Will {them} shut up shop?",
        (_us_strong_attack, "How many do {us} want?"),
        (_them_fav, "Can {them} outscore {us}?"),
    ],
    "worst attack": [
        (_them_out, "Could {them} spring a shock?"),
        "Where will {them} get a goal from?",
        "Can {them} trouble {us}?",
        "Will {them} nick one?",
        "How do {them} score here?",
        (_them_fav, "Have {them} got enough up front?"),
    ],
    "strength meets strength": [
        "Can {them} stop {us}?",
        "What gives first here?",
        "Will {us} crack {them}?",
        "Great attack or great defence?",
        "Can {us} break the wall?",
        "Can {them} hold {us}?",
    ],
    "neither holds": [
        "Is half-time just the warm-up?",
        "Will either side hold a lead?",
        "Who throws it away first?",
        "Can {us} or {them} see it out?",
        "Late drama between {us} and {them}?",
    ],
    "both blank": [
        "Who scores first, if anyone?",
        "Can either side find a goal?",
        "Will {us} or {them} break out?",
        "Who scores: {us} or {them}?",
        "One goal settles this?",
    ],
    "both slow": [
        "Who wakes up first?",
        "Will this only start after half-time?",
        "Can {us} or {them} start fast?",
        "Who starts: {us} or {them}?",
        "Will {us} or {them} strike first?",
    ],
    "second half": [
        "Will {us} wait for the second half?",
        "Can {them} hold on after the break?",
        "Will {us} run away late on?",
        "Will {us} hurt {them} late?",
        "Can {them} last the ninety?",
    ],
    "corners": [
        "Could corners settle it?",
        "Can {them} handle the corners?",
        "Will {us} settle it from a corner?",
        "How costly are corners for {them}?",
    ],
    "wall": [
        "Can {us} break {them} down?",
        "Will {us} get through {them}?",
        "Do {us} have a key for {them}?",
        "How do {us} unlock {them}?",
        "Can {us} find a crack?",
    ],
    "streak": [
        "Can {them} stop the streak?",
        "Who stops {us} now?",
        "Will {us} make it another?",
        "Can {them} end the run?",
        "Are {us} too hot to handle?",
    ],
    "long odds": [
        "Can {them} cause an upset?",
        "Is this as one-sided as it looks?",
        "Will {us} cruise through this?",
        "Can {them} stay in this?",
        "Do {them} have a puncher's chance?",
        (_us_strong_attack, "How many will {us} score?"),
    ],
    "clean sheets": [
        "Who blinks first?",
        "Can {them} score against {us}?",
        "Another clean sheet for {us}?",
        "Can {them} crack {us}?",
        "Will {us} shut {them} out?",
        "Do {them} have a way through?",
    ],
    "goals": [
        (_us_strong_attack, "Who can stop {us} scoring?"),
        "Will {us} break {them} down?",
        "Who finds the net first?",
        "Where do the goals come from?",
        (_us_strong_attack, "How do {them} hold {us}?"),
        "Can {us} unlock {them}?",
        (_us_strong_attack, "Can {us} keep scoring here?"),
        (_them_tight, "Can {us} breach {them}?"),
        (_them_leaky, "Will this one open up?"),
        (_us_fav, "Will {us} have too much?"),
        (_them_fav, "Can {them} outgun {us}?"),
    ],
}

GENERAL_QUESTIONS = [
    "Who wants it more, {us} or {them}?",
    "Can {us} see off {them}?",
    "Can {us} edge out {them}?",
    "Where do {us} hurt {them}?",
    "Can {them} spoil it for {us}?",
    "Will {us} or {them} blink?",
    "{us} or {them}?",
]


def _question_candidates(entries, us, them, score):
    options = []
    for entry in entries:
        condition, template = entry if isinstance(entry, tuple) else (None, entry)
        if condition and not condition(us, them):
            continue
        if "{score}" in template and not score:
            continue
        options.append((template, template.format(us=us.name, them=them.name, score=score)))
    return options


def pick_question(kind, us, them, score, used):
    """Choose a short question about the headline's finding. Each list has its best hook first."""
    kind_options = _question_candidates(QUESTIONS[kind], us, them, score)
    fitting = [option for option in kind_options if len(with_full_names(option[1])) <= MAX_QUESTION]
    unused = [option for option in fitting if not used[("question_text", option[1])]]
    if not unused:
        general = _question_candidates(GENERAL_QUESTIONS, us, them, score)
        gen_fitting = [option for option in general if len(with_full_names(option[1])) <= MAX_QUESTION]
        unused = [option for option in gen_fitting if not used[("question_text", option[1])]]
        pool = unused or fitting or gen_fitting or kind_options or general
    else:
        pool = unused

    def cost(option):
        template, text = option
        return (
            used[("question_text", text)],
            used[("question_template", template)],
            len(with_full_names(text)) > PREFER_QUESTION,
        )

    template, question = min(pool, key=cost)
    used[("question_template", template)] += 1
    used[("question_text", question)] += 1
    return question


def write_headline(home, away, used, teaser=""):
    """(headline, question) for one match. used counts the parts of earlier ones."""
    found = []
    for us, them in ((home, away), (away, home)):
        for kind, theme, striking, clause, score in troubles(them):
            for reply, fit, answer in replies(theme, us, them):
                found.append((striking + fit, [("kind", kind), ("reply", reply)], f"{clause}, {answer}.", (kind, us, them, score)))
        for kind, striking, text in pairs(us, them):
            found.append((striking, [("kind", kind), ("reply", kind)], f"{text}.", (kind, us, them, None)))
    for _, parts, text, _ in found:  # each half of a headline is a fact of its own, not to be told twice
        parts += [("sentence", half) for half in text.rstrip(".").split(", ")]
    fitting = [option for option in found if len(option[2]) <= LONGEST] or [min(found, key=lambda option: len(option[2]))]

    def cost(option):
        striking, parts, text, _ = option
        repeats = sum({"sentence": 20, "kind": 0.4, "reply": 0.4}[part[0]] * used[("headline", *part)] for part in parts)
        return repeats - striking, crc32(text.encode())

    _, parts, text, meta = min(fitting, key=cost)
    used.update(("headline", *part) for part in parts)
    return text[0].upper() + text[1:], pick_question(*meta, used)
