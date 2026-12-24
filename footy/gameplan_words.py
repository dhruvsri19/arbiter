"""The words of a game plan: which meetings of two teams say something, and how to say it.

Kept apart from footy/gameplan.py so that the wording can be edited without
touching any calculation.
"""
from typing import NamedTuple


class Meeting(NamedTuple):
    """One team's attack against the other's defence, in one kind of number."""
    family: str        # a plan has at most one point per family and direction
    attack: str        # the attacking team's rating
    defence: str       # the defending team's rating
    made: str
    allowed: str
    makes: str         # for the evidence: "Leeds take 14.1 shots"
    allows: str


MEETINGS = {
    "xg": Meeting("chances", "xg_for", "xg_against", "chances created", "chances allowed", "create {} xG", "allow {} xG"),
    "target": Meeting("chances", "target_for", "target_against", "shots on target", "shots on target allowed",
                      "have {} shots on target", "allow {} shots on target"),
    "shots": Meeting("chances", "shots_for", "shots_against", "shots taken", "shots allowed", "take {} shots", "allow {} shots"),
    # Only where nothing better exists: the Champions League data has goals alone.
    "goals": Meeting("chances", "goals_for", "goals_against", "goals scored", "goals conceded", "score {} goals", "concede {} goals"),
    "corners": Meeting("corners", "corners_for", "corners_against", "corners won", "corners conceded",
                       "win {} corners", "concede {} corners"),
    "second half": Meeting("halves", "second_half_for", "second_half_against", "goals after half-time",
                           "goals conceded after half-time", "score {} goals after half-time", "concede {} goals after half-time"),
}
UNITS = {"xg": "xG", "target": "shots on target", "shots": "shots", "goals": "goals", "corners": "corners"}
THEIRS, OURS, PROBLEM = "their weakness", "our strength", "our problem"
BEST, RESULTS = "our best measure", "our results"   # the first is no strength: only the best this team has

# (family, are we attacking?) -> {(our level, their level): (basis, title, wordings)}.
# A title that depends on the kind of chance is a dictionary. Pairs that say
# nothing useful, such as average against average, are missing on purpose.
RULES = {
    ("chances", True): {
        ("strong", "weak"): (THEIRS, {"xg": "Press the advantage", "target": "Test the goalkeeper", "shots": "Keep the shots coming", "goals": "Press the advantage"}, [
            "{us} are {our_rank} for {made}, and {them} are {their_rank} for {allowed}. That should suit this attack.",
            "{them} have trouble with exactly what {us} do well. They are {their_rank} for {allowed}, against {our_rank} for {made}.",
            "What {us} do often, {them} allow often: {our_rank} for {made} against {their_rank} for {allowed}.",
            "{them} are {their_rank} for {allowed}. That is a poor place to be weak against {us}, who are {our_rank} for {made}."]),
        ("middling", "weak"): (THEIRS, {"xg": "The opening is their defence", "target": "Make the goalkeeper work",
                                        "shots": "Shoot more than usual", "goals": "The opening is their defence"}, [
            "{us} are only average for {made}, but {them} are {their_rank} for {allowed}. That should count for more.",
            "The way in is {possessive_them} defence. They are {their_rank} for {allowed}, so {us} can hope for more than usual."]),
        ("weak", "weak"): (THEIRS, "A chance to get the attack going", [
            "{us} are {our_rank} for {made}, but {them} are {their_rank} for {allowed}. If the attack is going to improve, "
            "this is the sort of match for it.",
            "Two weak spots meet here. {us} are {our_rank} for {made}; {them} are {their_rank} for {allowed}."]),
        ("strong", "strong"): (OURS, "Something has to give", [
            "{us} are {our_rank} for {made}, but {them} are {their_rank} for {allowed}. Expect fewer openings than usual, "
            "so each one matters more.",
            "This attack usually gets its way, and so does {possessive_them} defence: {us} are {our_rank} for {made}, "
            "{them} {their_rank} for {allowed}."]),
        ("strong", "middling"): (OURS, "Trust the attack", [
            "{us} are {our_rank} for {made}. {them} are only average for {allowed}, so there is little reason to change what works.",
            "{them} are only average for {allowed}, which gives {us} no reason to hold back: they are {our_rank} for {made}."]),
        ("weak", "strong"): (PROBLEM, "Make a few chances count", [
            "Don't expect many openings. {us} are {our_rank} for {made}, and {them} are {their_rank} for {allowed}.",
            "Scoring looks like the hard part. {them} are {their_rank} for {allowed}, and {us} already struggle there: {our_rank} for {made}."]),
        ("middling", "strong"): (PROBLEM, "Be patient for chances", [
            "Chances will be harder to find than usual. {them} are {their_rank} for {allowed}, and {us} are only average for {made}.",
            "{them} are {their_rank} for {allowed}. {us} should expect a quiet spell or two."]),
        ("weak", "middling"): (PROBLEM, {"xg": "Create more than usual", "target": "Hit the target more", "shots": "Find more shots", "goals": "Find more goals"}, [
            "{us} are {our_rank} for {made}. {them} are about average for {allowed}, so the improvement has to come from {us}.",
            "{them} are only average for {allowed}. The bigger obstacle is {possessive_us} own record: {our_rank} for {made}."]),
    },
    ("chances", False): {
        ("weak", "strong"): (PROBLEM, {"xg": "Cut off the chances", "target": "Protect the goalkeeper", "shots": "Cut down their shots", "goals": "Keep their goals down"}, [
            "This is an awkward match-up at the back. {us} are {our_rank} for {allowed}, and {them} are {their_rank} for {made}.",
            "{them} are {their_rank} for {made}, and {us} are {our_rank} for {allowed}. That is an uncomfortable match-up.",
            "The hardest work is at the back: {us}, {our_rank} for {allowed}, have to stop {them}, who are {their_rank} for {made}.",
            "{them} attack where {us} are easiest to hurt: they are {their_rank} for {made}, against {our_rank} for {allowed}."]),
        ("middling", "strong"): (PROBLEM, {"xg": "Expect to defend more", "target": "Expect a busy goalkeeper", "shots": "Expect more shots than usual", "goals": "Expect to defend more"}, [
            "{them} are {their_rank} for {made}. {us} are only average for {allowed}, which may not be enough.",
            "{us} are about average for {allowed}, and this is a harder test than usual: {them} are {their_rank} for {made}."]),
        ("strong", "strong"): (OURS, "The defence faces a real test", [
            "{us} are {our_rank} for {allowed}, but {them} are {their_rank} for {made}. A result probably depends on that defence holding up.",
            "{them} are {their_rank} for {made}. Few sides look better placed to cope than {us}, {our_rank} for {allowed}."]),
        ("strong", "weak"): (OURS, "Build on the defence", [
            "{us} are {our_rank} for {allowed}, and {them} are {their_rank} for {made}. That is a solid base to work from.",
            "{them} are {their_rank} for {made} and now meet a side that is {our_rank} for {allowed}. {us} can afford to be patient.",
            "Being {our_rank} for {allowed} should be worth something against {them}, who are {their_rank} for {made}."]),
        ("strong", "middling"): (OURS, "Lean on the defence", [
            "{us} are {our_rank} for {allowed}, and {them} are about average for {made}.",
            "{them} are only average for {made}, and {us} are {our_rank} for {allowed}. That is a base to work from."]),
        ("middling", "weak"): (THEIRS, "Take a few more risks", [
            "{them} are {their_rank} for {made}, so pushing forward should carry less risk than usual.",
            "{possessive_them} attack has not been one to fear: {their_rank} for {made}. That leaves some room to be bolder."]),
        ("weak", "weak"): (THEIRS, "An easier day for the defence", [
            "{us} are {our_rank} for {allowed}, but {them} are {their_rank} for {made}. There are harder places to put a defence right.",
            "A shaky defence gets some relief: {us} are {our_rank} for {allowed}, but {them} are {their_rank} for {made}."]),
        ("weak", "middling"): (PROBLEM, {"xg": "Tighten up at the back", "target": "Allow fewer shots on target", "shots": "Allow fewer shots", "goals": "Tighten up at the back"}, [
            "{them} are only average for {made}, but {us} are {our_rank} for {allowed}.",
            "The danger here is mostly of {possessive_us} own making. They are {our_rank} for {allowed}, while {them} are only average for {made}."]),
    },
    ("corners", True): {
        ("strong", "weak"): (THEIRS, "Win corners", [
            "{us} are {our_rank} for {made}, and {them} are {their_rank} for {allowed}. The data doesn't say how many corners lead to goals, "
            "but there should be plenty.",
            "Expect {us} to have plenty of corners: {them} are {their_rank} for {allowed}, and {us} are {our_rank} for {made}.",
            "Corners suit {us} here. They are {our_rank} for {made}, and {them} are {their_rank} for {allowed}."]),
        ("middling", "weak"): (THEIRS, "Win corners", [
            "{them} are {their_rank} for {allowed}, so time spent on corner routines could be worth more than usual.",
            "Corners may be a way in: {them} are {their_rank} for {allowed}."]),
        ("strong", "middling"): (OURS, "Keep winning corners", [
            "{us} are {our_rank} for {made}, and {them} are about average for {allowed}. That supply should continue.",
            "Corners are a regular source of pressure for {us}, {our_rank} for {made}. {them} are only average for {allowed}.",
            "{us}, {our_rank} for {made}, should get their usual share: {them} are about average for {allowed}."]),
    },
    ("corners", False): {
        ("weak", "strong"): (PROBLEM, "Give away fewer corners", [
            "{us} are {our_rank} for {allowed}, and {them} are {their_rank} for {made}. There could be a lot of them to defend.",
            "{them} are {their_rank} for {made}. {us} are {our_rank} for {allowed}, so expect plenty to defend."]),
        ("middling", "strong"): (PROBLEM, "Be ready for corners", [
            "{them} are {their_rank} for {made}, so there will probably be more to defend than usual.",
            "Set pieces need attention: {them} are {their_rank} for {made}."]),
    },
    ("halves", True): {
        ("strong", "weak"): (THEIRS, "Finish the stronger", [
            "Level at the break would be no bad thing. {us} are {our_rank} for {made}, and {them} are {their_rank} for {allowed}.",
            "There should be goals in the second half for {us}: they are {our_rank} for {made}, and {them} are {their_rank} for {allowed}."]),
        ("strong", "strong"): (OURS, "The second half could settle it", [
            "Both sides are good after the break. {us} are {our_rank} for {made}, {them} {their_rank} for {allowed}.",
            "{us} are {our_rank} for {made}, but {them} are {their_rank} for {allowed}. One of those has to slip.",
            "After the break {us} are {our_rank} for {made}. {them} are {their_rank} for {allowed}, so it should be the harder half for both.",
            "{them} are {their_rank} for {allowed}, and that is just what {us} like to test: {our_rank} for {made}."]),
        ("middling", "weak"): (THEIRS, "Keep going after the break", [
            "{them} are {their_rank} for {allowed}. Being behind at half-time need not be the end of it.",
            "Whatever the score at the break, {them} have been vulnerable after it: {their_rank} for {allowed}."]),
    },
    ("halves", False): {
        ("weak", "strong"): (PROBLEM, "Hold on after half-time", [
            "Being ahead of {them} at half-time may not settle it. They are {their_rank} for {made}, and {us} are {our_rank} for {allowed}.",
            "The second half is one to worry about: {us} are {our_rank} for {allowed}, and {them} are {their_rank} for {made}."]),
        ("middling", "strong"): (PROBLEM, "Stay alert after the break", [
            "{them} are {their_rank} for {made}. A quiet first half would not mean the danger has passed.",
            "The danger doesn't end at the break: {them} are {their_rank} for {made}."]),
    },
}

# When the approach is to wait, a title may not say the opposite.
CAREFUL = {
    "Take a few more risks": ("Less to fear than usual", [
        "{them} are {their_rank} for {made}, so {us} can hold their shape without sitting too deep.",
        "{possessive_them} attack has not been one to fear: {their_rank} for {made}. There is no need to camp in front of goal."]),
    "Trust the attack": ("The attack can hurt them", [
        "{us} are {our_rank} for {made}, and {them} are only average for {allowed}. A few good attacks may be enough."]),
}

# What went wrong lately, tied to the point it matters for. A problem never
# creates a point: it only adds a sentence to one that the ratings support.
# problem title -> ((kind of point, is it about attacking?), about us, about them)
LINKS = {
    "Good chances go begging": (("chances", True),
                                "{name} have made good chances lately and wasted them, in {count} of their last {of} matches.", None),
    "Better side, no win": (("chances", True),
                            "{name} have been clearly the better side without winning in {count} of their last {of} matches, "
                            "so taking chances matters as much as making them.", None),
    "Goals dry up": (("chances", True), "{name} have failed to score in {count} of their last {of} matches.", None),
    "Plenty of shots, little danger": (("chances", True),
                                       "In {count} of their last {of} matches {name} had plenty of shots but few good chances.", None),
    "Few chances, but costly ones": (("chances", False),
                                     "{name} have conceded far more than the chances were worth in {count} of their last {of} matches.",
                                     "{name} have conceded far more than the chances were worth in {count} of their last {of} matches."),
    "Behind at half-time": (("chances", False),
                            "{name} have been behind at half-time in {count} of their last {of} matches.",
                            "{name} have been behind at half-time in {count} of their last {of} matches."),
    "Half-time leads slip": (("halves", False),
                             "{name} have led at the break {times} times lately and failed to win {count} of those matches.",
                             "{name} have led at the break {times} times lately and failed to win {count} of those matches."),
    "Second halves get away from them": (("halves", False),
                                         "{name} have conceded at least twice after half-time in {count} of their last {of} matches.",
                                         "{name} have conceded at least twice after half-time in {count} of their last {of} matches."),
}

# Where our own attack is hard to place, but their defence is not.
WEAK_DEFENCE = [
    "{them} are {their_rank} for {allowed}. That is a real weakness, and the first thing to aim at.",
    "The first thing to aim at is {possessive_them} defence, {their_rank} for {allowed}.",
    "{us} should look no further than {possessive_them} record for {allowed}: {their_rank}."]

# A warning that has to be there, said in more than one way.
DIFFERENT_LEAGUES = [
    "The two sides play in different leagues, so their ranks can't be compared directly.",
    "Each rank is within a team's own league, and these are different leagues, so compare them with care.",
    "These numbers come from different leagues, and nothing here says which league is harder.",
    "Remember that the ranks belong to different leagues: they place each side at home, not against the other.",
    "The two clubs are ranked in different leagues, so equal ranks need not mean equal strength.",
    "With two different leagues behind them, the ranks say how each side does in its own.",
    "The ranks are from different leagues, so third in one may be worth more than third in the other."]
SMALL_SAMPLE = [
    "These ranks rest on only {count} Champions League matches each, a small sample.",
    "All of this comes from {count} Champions League matches a side, which is a small sample.",
    "With {count} Champions League matches played, this is a small sample, and one big score moves a rank a long way.",
    "A small sample stands behind these ranks: {count} Champions League matches for each side.",
    "Only {count} Champions League matches stand behind each rank: a small sample, to be read with care."]
