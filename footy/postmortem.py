"""What went wrong, and right, in a team's matches so far.

One verdict per match, then the problems that keep coming back, then what
opponents did differently when the team dropped points. All of it describes the
past. Whether it says anything about the next match is decided in ratings.py.

"League" below is {"xg": ..., "shots": ...}: the average per team and match, so
that "a lot" means a lot in this league.
"""
import statistics

from footy.ratings import STATISTICS, values
from footy.report import WEAK_SAMPLE

RECENT = 10          # matches explained one by one
A_LOT, A_LITTLE = 1.2, 0.8   # times the league average
CLEAR_GAP = 0.5      # xG between the sides before one of them deserved more
FINISHING = 0.75     # goals above or below xG before finishing decided a match
MIN_TIMES = 3        # before a problem counts as recurring
MORE_THAN_MOST = 1.25  # times as often as the average team in the league
SAME_MATCHES = 0.6   # two problems sharing this many matches are one problem
MIN_CONTRAST = 0.5   # standard deviations between dropped points and wins


def league_averages(rows):
    """(averages, spreads) of each statistic over single matches."""
    found = {name: values(rows, f"{name}_for") for name in STATISTICS}
    return ({name: statistics.mean(numbers) if numbers else None for name, numbers in found.items()},
            {name: statistics.pstdev(numbers) if numbers else None for name, numbers in found.items()})


def xg_limits(league):
    """What counts as few and many chances, rounded so the text shows the exact limits used."""
    average = league["xg"] or 0.0  # no xG at all: no match has any, so the limits are never used
    return round(average * A_LITTLE, 1), round(average * A_LOT, 1)


def day(date):
    return f"{date.day} {date:%B}"


def possessive(name):
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def weak_evidence(sample):
    if sample >= WEAK_SAMPLE:
        return ""
    return f" This is weak evidence: it rests on only {'one match' if sample == 1 else f'{sample} matches'}."


def result(row):
    margin = row["goals_for"] - row["goals_against"]
    return "W" if margin > 0 else "L" if margin < 0 else "D"


def points(rows):
    return sum({"W": 3, "D": 1, "L": 0}[result(row)] for row in rows)


def has(row, *fields):
    return all(row[field] is not None for field in fields)


# ---------------------------------------------------------------- One match

def led_at_half_time(row):
    return has(row, "half_for", "half_against") and row["half_for"] > row["half_against"]


def trailed_at_half_time(row):
    return has(row, "half_for", "half_against") and row["half_for"] < row["half_against"]


def lost_a_player(row):
    """Sent off more often than the opponent. The files don't say in which minute."""
    return has(row, "reds_for", "reds_against") and row["reds_for"] > row["reds_against"]


def judge(row, league):
    """The name of the verdict: a key of VERDICTS.

    The order matters. A red card or a lost lead explains a result better than
    the chances do, because it changes what the chances mean.
    """
    margin = row["goals_for"] - row["goals_against"]
    outcome = result(row)
    if outcome != "W" and lost_a_player(row):
        return "red card"
    if outcome != "W" and led_at_half_time(row):
        return "lead lost" if outcome == "L" else "lead slipped"
    if outcome == "W" and lost_a_player(row):
        return "won short-handed"
    if outcome == "W" and trailed_at_half_time(row):
        return "turned round"
    if outcome == "D" and trailed_at_half_time(row) and row["half_against"] - row["half_for"] >= 2:
        return "comeback draw"
    if not has(row, "xg_for", "xg_against"):
        return {"W": "win", "D": "draw", "L": "defeat"}[outcome]

    # Rounded as in the text, so that a verdict never disagrees with the numbers beside it.
    ours, theirs = round(row["xg_for"], 1), round(row["xg_against"], 1)
    gap = round(ours - theirs, 1)
    missed = ours - row["goals_for"]          # goals the chances were worth, but did not bring
    punished = row["goals_against"] - theirs
    few, many = xg_limits(league)
    if outcome == "W":
        if gap <= -CLEAR_GAP:
            return "lucky win" if margin == 1 else "clinical win"
        if gap >= CLEAR_GAP:
            return "close but deserved" if margin == 1 else "comfortable win" if margin >= 3 else "deserved win"
        if margin == 1:
            return "narrow win"
        return "clinical win" if -missed >= FINISHING else "efficient win"
    if outcome == "D":
        if gap >= CLEAR_GAP:
            return "wasteful draw" if missed >= FINISHING and ours >= league["xg"] else "points dropped"
        if gap <= -CLEAR_GAP:
            return "lucky point"
        return "quiet draw" if max(ours, theirs) <= few else "fair draw"
    if gap <= -CLEAR_GAP:
        if theirs >= many:
            return "outplayed" if ours <= few else "too open"
        return "too blunt" if ours <= few else "deserved defeat"
    # Beaten without being second best: the finishing decided it.
    if missed >= max(punished, FINISHING) and ours >= league["xg"]:
        return "wasteful defeat"
    if punished >= FINISHING:
        return "punished"
    if max(ours, theirs) <= few:
        return "tight defeat"
    return "narrow defeat" if margin == -1 else "second best"


# verdict -> (words to show, ways to say why). Two versions where a team often
# gets the same verdict, so that a list of ten matches does not repeat itself.
VERDICTS = {
    "red card": ("A man down", ["They had a man sent off and finished with {xgf} xG to {xga}; the data doesn't say when the card came",
                                "They ended the match a player short, with {xgf} xG for and {xga} against; the minute of the card isn't recorded"]),
    "lead lost": ("Lead thrown away", ["They were {half} up at the break and lost {score}",
                                       "Ahead {half} at half-time, they conceded {later} after it"]),
    "lead slipped": ("Lead let slip", ["They led {half} at the break and had to settle for {score}",
                                       "A {half} half-time lead was only worth a point"]),
    "won short-handed": ("Won despite red card", ["They had a man sent off and still won, with {xgf} xG to {xga}"]),
    "turned round": ("Turned it round", ["They were {half} down at half-time and scored {scored_later} after it",
                                         "Trailing {half} at the break, they won the second half {second_half}"]),
    "comeback draw": ("Rescued a point", ["They were {half} down at half-time and still got {score}"]),
    "win": ("A win", ["They won {score}; there is no xG for this match"]),
    "draw": ("A draw", ["It finished {score}; there is no xG for this match"]),
    "defeat": ("A defeat", ["They lost {score}; there is no xG for this match"]),
    "lucky win": ("Won, but lucky", ["{opponent} had the better chances, {xga} xG to {xgf}, but lost",
                                     "They won with {xgf} xG while allowing {xga}; most such matches go the other way"]),
    "clinical win": ("Clinical win", ["{goals} from {xgf} xG: the finishing did more than the chances",
                                      "The chances were worth {xgf} xG to {xga}, but they took theirs and won {score}"]),
    "efficient win": ("Efficient win", ["Little between the sides on chances ({xgf} xG to {xga}), but {opponent} couldn't take theirs",
                                        "They won {score} without making much more than {opponent}: {xgf} xG to {xga}"]),
    "narrow win": ("Narrow win", ["{xgf} xG to {xga} says it could have gone either way",
                                  "One goal settled a match with even chances, {xgf} xG to {xga}"]),
    "close but deserved": ("Closer than deserved", ["They had the better of it, {xgf} xG to {xga}, but won by only one",
                                                    "{xgf} xG to {xga} deserved more than a one-goal win"]),
    "deserved win": ("Deserved win", ["{shots_for} shots to {shots_against} and {xgf} xG to {xga}: the better side won",
                                      "They made more ({xgf} xG) and allowed less ({xga})"]),
    "comfortable win": ("Comfortable win", ["Well on top, with {xgf} xG to {xga} and {shots_for} shots to {shots_against}",
                                            "A {score} win backed up by the chances, {xgf} xG to {xga}"]),
    "wasteful draw": ("Wasted chances", ["{goals} from {xgf} xG; {opponent} made {xga}",
                                         "They made enough to win, {xgf} xG to {xga}, but scored {goals_number}"]),
    "points dropped": ("Two points dropped", ["They had the better chances, {xgf} xG to {xga}, and didn't win",
                                              "{xgf} xG to {xga} would normally be enough"]),
    "lucky point": ("Lucky point", ["{opponent} had the better chances, {xga} xG to {xgf}",
                                    "A point from {xgf} xG while allowing {xga} is a good return"]),
    "quiet draw": ("Few chances", ["Neither side made much: {xgf} xG to {xga}"]),
    "fair draw": ("Fair draw", ["{xgf} xG to {xga} is close enough to call it fair",
                                "Not much between them on chances either, {xgf} xG to {xga}"]),
    "outplayed": ("Clearly outplayed", ["Second best at both ends, with {xgf} xG for and {xga} against",
                                "They were outshot {shots_against} to {shots_for} and lost the chances {xga} xG to {xgf}"]),
    "too open": ("Too many chances allowed", ["They made {xgf} xG of their own but let {opponent} have {xga}",
                                              "{opponent} got {shots_against} shots and {xga} xG, too much to outscore"]),
    "too blunt": ("Too few chances", ["They made only {xgf} xG, while {opponent} made {xga}",
                                      "The defence held {opponent} to {xga} xG, but they made only {xgf} themselves"]),
    "deserved defeat": ("Deserved defeat", ["{opponent} had the better chances, {xga} xG to {xgf}"]),
    "wasteful defeat": ("Wasted chances", ["{xgf} xG brought {goals_lower}, and {opponent} won with {xga}",
                                           "They made enough to take something, {xgf} xG to {xga}, but scored {goals_number}"]),
    "punished": ("Punished by finishing", ["{opponent} scored {conceded_number} from {xga} xG",
                                           "They allowed only {xga} xG and conceded {conceded_number}"]),
    "tight defeat": ("Lost a tight one", ["Few chances either way ({xgf} xG to {xga}), and {opponent} took theirs"]),
    "narrow defeat": ("Narrow defeat", ["One goal in it, and the chances were close too: {xgf} xG to {xga}",
                                        "They lost by one with {xgf} xG to {xga}, so there was little in it"]),
    "second best": ("Beaten on finishing", ["The chances were close, {xgf} xG to {xga}, but the score wasn't"]),
}

# For the verdicts that don't need xG but mention it.
WITHOUT_XG = {
    "red card": ["They had a man sent off, and it finished {score}; there is no xG for this match"],
    "won short-handed": ["They had a man sent off and still won {score}; there is no xG for this match"],
}


def count_goals(number):
    words = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    word = words[int(number)] if number < len(words) else f"{number:.0f}"
    return f"{word} goal{'' if number == 1 else 's'}"


def shots_agree(row):
    """Shots only support a verdict if the side with better chances also shot more."""
    if not has(row, "shots_for", "shots_against", "xg_for", "xg_against"):
        return False
    return (row["shots_for"] - row["shots_against"]) * (row["xg_for"] - row["xg_against"]) > 0


def explain(row, verdict, turn=0):
    """One sentence on one match. turn picks the wording."""
    def number(field):
        return "?" if row[field] is None else f"{row[field]:.0f}"

    def xg(field):
        return "?" if row[field] is None else f"{row[field]:.1f}"

    known_half = has(row, "half_for", "half_against")
    half = sorted((row["half_for"], row["half_against"]), reverse=True) if known_half else (0, 0)
    later = [row[f"goals_{side}"] - (row[f"half_{side}"] or 0) for side in ("for", "against")]
    goals = count_goals(row["goals_for"])
    ways = VERDICTS[verdict][1] if has(row, "xg_for", "xg_against") else WITHOUT_XG.get(verdict, VERDICTS[verdict][1])
    ways = [way for way in ways if shots_agree(row) or "{shots_" not in way] or ways
    text = ways[turn % len(ways)].format(
        opponent=row["opponent"], score=f"{row['goals_for']:.0f}-{row['goals_against']:.0f}",
        half=f"{half[0]:.0f}-{half[1]:.0f}", second_half=f"{later[0]:.0f}-{later[1]:.0f}",
        later=count_goals(later[1]), scored_later=count_goals(later[0]),
        xgf=xg("xg_for"), xga=xg("xg_against"),
        shots_for=number("shots_for"), shots_against=number("shots_against"),
        goals=goals[0].upper() + goals[1:], goals_lower=goals,
        goals_number="none" if not row["goals_for"] else f"{row['goals_for']:.0f}",
        conceded_number=f"{row['goals_against']:.0f}")
    if has(row, "reds_for", "reds_against") and row["reds_against"] > row["reds_for"]:
        text += (f", and {row['opponent']} had a man sent off" if result(row) == "W" else
                 f", even though {row['opponent']} had a man sent off")
    return text + "."


def last_matches(rows, league, count=RECENT):
    """The newest matches first, each with a verdict and a reason."""
    shown, used = [], {}
    for row in reversed(rows[-count:]):
        verdict = judge(row, league)
        turn = used.get(verdict, 0)
        used[verdict] = turn + 1
        numbers = {f"{name}_{side}": row[f"{name}_{side}"] for name in ("goals", "half", "xg", "shots")
                   for side in ("for", "against")}
        shown.append({"date": f"{row['date']:%Y-%m-%d}", "opponent": row["opponent"], "venue": row["venue"],
                      **{name: value if value is None or name.startswith("xg") else int(value)
                         for name, value in numbers.items()},
                      "result": result(row), "verdict": VERDICTS[verdict][0], "why": explain(row, verdict, turn)})
    return shown


# ---------------------------------------------------------------- Recurring problems

# Each problem is a question asked of one match: (which matches could show it,
# which did, title, text, how to describe the worst case).
def problem_rules(league):
    few, many = xg_limits(league)

    def every(*fields):
        return lambda row: has(row, *fields)

    return [
        (every("xg_for"), lambda row: row["xg_for"] <= few, "The attack goes missing",
         "In {count} of the last {of} matches they made {few:.1f} xG or less, when the league average is {usual_xg:.1f}.",
         lambda row: row["xg_for"], "{xg_for:.1f} xG {place} {opponent}"),
        (every("xg_against"), lambda row: row["xg_against"] >= many, "Opponents get too many chances",
         "{count} of the last {of} opponents reached {many:.1f} xG or more. The league average is {usual_xg:.1f}.",
         lambda row: -row["xg_against"], "{xg_against:.1f} xG allowed {place} {opponent}"),
        (every("xg_for"), lambda row: row["xg_for"] >= league["xg"] and row["xg_for"] - row["goals_for"] >= FINISHING,
         "Good chances go begging",
         "They have made enough to score more in {count} of the last {of} matches. Finishing swings a lot from month to "
         "month, so this may pass.",
         lambda row: row["goals_for"] - row["xg_for"], "{goals_for:.0f} scored from {xg_for:.1f} xG {place} {opponent}"),
        (every("xg_for", "xg_against"), lambda row: row["xg_for"] - row["xg_against"] >= CLEAR_GAP and result(row) != "W",
         "Better side, no win", "In {count} of the last {of} matches they had clearly the better chances and still didn't win.",
         lambda row: row["xg_against"] - row["xg_for"],
         "{goals_for:.0f}-{goals_against:.0f} with {xg_for:.1f} xG to {xg_against:.1f} {place} {opponent}"),
        (every("shots_for"), lambda row: row["goals_for"] == 0, "Goals dry up",
         "They have failed to score in {count} of the last {of} matches.",
         lambda row: -row["shots_for"], "no goal from {shots_for:.0f} shots {place} {opponent}"),
        (every("xg_against"), lambda row: row["goals_against"] - row["xg_against"] >= FINISHING, "Few chances, but costly ones",
         "{count} of the last {of} opponents scored well above what their chances were worth. That can be goalkeeping, "
         "good finishing or plain bad luck, and it rarely lasts.",
         lambda row: row["xg_against"] - row["goals_against"], "{goals_against:.0f} conceded from {xg_against:.1f} xG {place} {opponent}"),
        (every("half_for", "half_against"), trailed_at_half_time, "Behind at half-time",
         "They have trailed at the break in {count} of the last {of} matches.",
         lambda row: row["half_for"] - row["half_against"], "{half_for:.0f}-{half_against:.0f} at the break {place} {opponent}"),
        (led_at_half_time, lambda row: result(row) != "W", "Half-time leads slip",
         "They led at half-time in {of} of the last {matches} matches and failed to win {count} of those.",
         lambda row: row["goals_for"] - row["goals_against"], "{half_for:.0f}-{half_against:.0f} became {goals_for:.0f}-{goals_against:.0f} {place} {opponent}"),
        (every("half_for", "half_against"), lambda row: row["goals_against"] - row["half_against"] >= 2, "Second halves get away from them",
         "They have conceded at least twice after the break in {count} of the last {of} matches.",
         lambda row: row["half_against"] - row["goals_against"], "from {half_for:.0f}-{half_against:.0f} at the break to {goals_for:.0f}-{goals_against:.0f} {place} {opponent}"),
        (every("shots_for", "xg_for"), lambda row: row["shots_for"] >= league["shots"] and row["xg_for"] < league["xg"],
         "Plenty of shots, little danger",
         "In {count} of the last {of} matches they shot as often as an average side or more, but the chances were worth less "
         "than average.",
         lambda row: row["xg_for"] / row["shots_for"], "{shots_for:.0f} shots worth {xg_for:.1f} xG {place} {opponent}"),
        (every("reds_for"), lambda row: row["reds_for"] > 0, "Red cards",
         "They have had a player sent off in {count} of the last {of} matches. Cards rarely follow a pattern, but they have cost points.",
         points_from_one, "{goals_for:.0f}-{goals_against:.0f} {place} {opponent}"),
    ]


def points_from_one(row):
    return points([row])


def problems(rows, league_rows, league):
    """Up to three things that keep going wrong, the ones that cost most points first.

    A problem must happen clearly more often than it does to other teams in the
    league: everyone trails at half-time now and then.
    """
    recent = rows[-RECENT:]
    few, many = xg_limits(league)
    found = []
    for applies, happened, title, text, how_bad, example in problem_rules(league):
        chances = [row for row in recent if applies(row)]
        times = [row for row in chances if happened(row)]
        others = [row for row in league_rows if applies(row)]
        if not times or points(times) == 3 * len(times):  # it has cost nothing
            continue
        usual = sum(map(happened, others)) / len(others)
        needed = 2 if applies is led_at_half_time or title == "Red cards" else MIN_TIMES
        if len(times) < needed or len(times) / len(chances) < MORE_THAN_MOST * usual:
            continue
        worst = min(times, key=how_bad)
        place = "at home to" if worst["venue"] == "H" else "away to"
        shown = text.format(count=len(times), of=len(chances), matches=len(recent),
                            few=few, many=many, usual_xg=league["xg"] or 0)
        found.append((3 * len(times) - points(times), {
            "title": title, "text": shown + weak_evidence(len(chances)),
            "evidence": f"{points(times)} point{'' if points(times) == 1 else 's'} from those {len(times)} matches. Worst: "
                        f"{example.format(place=place, **worst)}, {day(worst['date'])}. "
                        f"League average: {usual:.0%} of matches",
            "count": len(times), "of": len(chances), "dates": [f"{row['date']:%Y-%m-%d}" for row in reversed(times)]}))
    chosen = []
    for _, problem in sorted(found, key=lambda item: -item[0]):
        dates = set(problem["dates"])
        if all(len(dates & set(other["dates"])) < SAME_MATCHES * min(len(dates), len(other["dates"])) for other in chosen):
            chosen.append(problem)
    return chosen[:3]


# ---------------------------------------------------------------- What beat them

CONTRASTS = {  # what opponents did -> (more of it, less of it, unit)
    "xg": ("made better chances", "made poorer chances", "xG"),
    "shots": ("shot more", "shot less", "shots"),
    "target": ("hit the target more", "hit the target less", "shots on target"),
    "corners": ("won more corners", "won fewer corners", "corners"),
    "fouls": ("fouled more", "fouled less", "fouls"),
}


def beaten_by(rows, spreads, opponent, opponent_ratings):
    """What opponents did differently when this team failed to win, or None.

    The contrast describes these matches only. In past seasons it did not repeat
    at all from one half to the next (see docs/gameplan.md), so no plan uses it.
    """
    won = [row for row in rows if result(row) == "W"]
    other = [row for row in rows if result(row) != "W"]
    if min(len(won), len(other)) < 2:
        return None

    def compare(name, side="against"):
        ours, theirs = values(won, f"{name}_{side}"), values(other, f"{name}_{side}")
        if min(len(ours), len(theirs)) < 2 or not spreads[name]:
            return None
        before, after = statistics.mean(ours), statistics.mean(theirs)
        return (after - before) / spreads[name], before, after, name

    found = [contrast for name in CONTRASTS if (contrast := compare(name))]
    if not found:
        return None
    size, when_won, when_not, name = max(found, key=lambda contrast: abs(contrast[0]))
    own = compare("xg", "for")
    sample = min(len(won), len(other))
    if abs(size) >= MIN_CONTRAST:
        more, less, unit = CONTRASTS[name]
        text = f"In the {len(other)} matches they failed to win, opponents {more if size > 0 else less} than in the {len(won)} they won."
        if size < 0 and name != "fouls":
            text += " Sides that are behind push forward, so this may be the score at work."
        evidence = f"Opponents averaged {when_not:.1f} {unit} in those matches, {when_won:.1f} in the wins"
        rating = opponent_ratings.get(f"{name}_for")
        if rating:
            text += f" {opponent} average {rating['exact']:.1f} {unit} a match; the average in their league is {rating['average']:.1f}."
    elif own and own[0] <= -MIN_CONTRAST:
        text = (f"Opponents did much the same in the {len(other)} matches they failed to win as in the {len(won)} they won. "
                "What changed was their own attack.")
        evidence = f"Own xG: {own[2]:.1f} per match without a win, {own[1]:.1f} in the wins"
    else:
        text = (f"No clear pattern. Opponents did much the same in the {len(other)} matches they failed to win as in the "
                f"{len(won)} they won.")
        evidence = f"The biggest difference was small: {when_not:.1f} {CONTRASTS[name][2]} against {when_won:.1f}"
    return {"text": text + weak_evidence(sample), "evidence": evidence, "sample": sample}
