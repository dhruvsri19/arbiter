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

# (family, are we attacking?) -> {(our level, their level): (basis, title, wordings)}.
# A title that depends on the kind of chance is a dictionary. Pairs that say
# nothing useful, such as average against average, are missing on purpose.
RULES = {
    ("chances", True): {
        ("strong", "weak"): (THEIRS, {"xg": "Press the advantage", "target": "Test the goalkeeper", "shots": "Keep the shots coming", "goals": "Press the advantage"}, [
            "{us} are {our_rank} for {made}, and {them} are {their_rank} for {allowed}. That should suit this attack.",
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
            "{them} are {their_rank} for {made}, and {us} are {our_rank} for {allowed}. That is an uncomfortable match-up."]),
        ("middling", "strong"): (PROBLEM, {"xg": "Expect to defend more", "target": "Expect a busy goalkeeper", "shots": "Expect more shots than usual", "goals": "Expect to defend more"}, [
            "{them} are {their_rank} for {made}. {us} are only average for {allowed}, which may not be enough.",
            "{us} are about average for {allowed}, and this is a harder test than usual: {them} are {their_rank} for {made}."]),
        ("strong", "strong"): (OURS, "The defence faces a real test", [
            "{us} are {our_rank} for {allowed}, but {them} are {their_rank} for {made}. A result probably depends on that defence holding up.",
            "{them} are {their_rank} for {made}. Few sides look better placed to cope than {us}, {our_rank} for {allowed}."]),
        ("strong", "weak"): (OURS, "Build on the defence", [
            "{us} are {our_rank} for {allowed}, and {them} are {their_rank} for {made}. One goal could go a long way.",
            "{them} are {their_rank} for {made} and now meet a side that is {our_rank} for {allowed}. {us} can afford to be patient."]),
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
            "Expect plenty of corners. {them} are {their_rank} for {allowed}, and {us} are {our_rank} for {made}."]),
        ("middling", "weak"): (THEIRS, "Win corners", [
            "{them} are {their_rank} for {allowed}, so time spent on corner routines could be worth more than usual.",
            "Corners may be a way in: {them} are {their_rank} for {allowed}."]),
        ("strong", "middling"): (OURS, "Keep winning corners", [
            "{us} are {our_rank} for {made}, and {them} are about average for {allowed}. That supply should continue.",
            "Corners are a regular source of pressure for {us}, {our_rank} for {made}. {them} are only average for {allowed}."]),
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
            "{us} are {our_rank} for {made}, but {them} are {their_rank} for {allowed}. One of those has to slip."]),
        ("middling", "weak"): (THEIRS, "Keep going after the break", [
            "{them} are {their_rank} for {allowed}. Being behind at half-time need not be the end of it.",
            "Whatever the score at the break, {them} have been vulnerable after it: {their_rank} for {allowed}."]),
    },
    ("halves", False): {
        ("weak", "strong"): (PROBLEM, "Hold on after half-time", [
            "A half-time lead may not settle it. {them} are {their_rank} for {made}, and {us} are {our_rank} for {allowed}.",
            "The second half is one to worry about: {us} are {our_rank} for {allowed}, and {them} are {their_rank} for {made}."]),
        ("middling", "strong"): (PROBLEM, "Stay alert after the break", [
            "{them} are {their_rank} for {made}. A quiet first half would not mean the danger has passed.",
            "The danger doesn't end at the break: {them} are {their_rank} for {made}."]),
    },
}

# (attacking team's level, defending team's level) -> ways to open the match page.
HEADLINES = {
    ("strong", "weak"): ["The question is whether {dfn}, {dfn_rank} for {allowed}, can keep out {att}, {att_rank} for {made}.",
                         "{att} are {att_rank} for {made} and {dfn} are {dfn_rank} for {allowed}, so this may be decided at the {dfn} end."],
    ("strong", "strong"): ["It may come down to whether {att}, {att_rank} for {made}, can get through {dfn}, {dfn_rank} for {allowed}.",
                           "Strength meets strength: {att} are {att_rank} for {made}, {dfn} {dfn_rank} for {allowed}."],
    ("middling", "weak"): ["{possessive_dfn} defence looks like the soft spot: they are {dfn_rank} for {allowed}.",
                           "Much depends on whether {att} can get at {dfn}, who are {dfn_rank} for {allowed}."],
    ("weak", "weak"): ["{att} are {att_rank} for {made}, but {dfn} are {dfn_rank} for {allowed}, and one of those has to give.",
                       "Which shows more: {possessive_att} attack, {att_rank} for {made}, or {possessive_dfn} defence, {dfn_rank} for {allowed}?"],
    ("weak", "strong"): ["Goals may be hard to find for {att}, {att_rank} for {made}, against {dfn}, {dfn_rank} for {allowed}.",
                         "{att} may not get many openings: they are {att_rank} for {made}, and {dfn} are {dfn_rank} for {allowed}."],
    ("strong", "middling"): ["{possessive_att} attack is what stands out: they are {att_rank} for {made}.",
                             "The question for {dfn} is how to slow down {att}, who are {att_rank} for {made}."],
    ("middling", "strong"): ["{possessive_dfn} defence is what stands out: they are {dfn_rank} for {allowed}.",
                             "{att} need a way through {dfn}, who are {dfn_rank} for {allowed}."],
    ("weak", "middling"): ["{possessive_att} attack is the doubt: they are {att_rank} for {made}.",
                           "Much depends on {att} finding more going forward, where they are {att_rank} for {made}."],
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
