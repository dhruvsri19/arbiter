"""One team as the tactics rules see it: ratings, forecast, last ten matches, best numbers and predicted eleven."""
import re
from collections import Counter
from types import SimpleNamespace
from typing import NamedTuple

from footy.assets import against_stronger
from footy.people import Eleven
from footy.postmortem import A_LOT, CLEAR_GAP, FINISHING, RECENT, has, possessive, result
from footy.ratings import can_drive, level, pick, quality, show, standing

FAVOURITE = 0.10     # this much more likely to win than the opponent: a favourite
LEVEL = 4            # percentage points between the two chances of winning, to call them equal
# Forecast goals for one team. Every sentence about how much a team will score
# uses these, so that the two sides of a match can't be told opposite things.
HARDLY_ANY, FEW_GOALS, USUAL, MANY_GOALS, PLENTY = 0.9, 1.1, 1.3, 1.6, 2.2
CLOSE_GAME, OPEN_GAME = 2.8, 3.2     # forecast goals for both together
CHANCES = ("xg", "shots", "target", "goals")   # the kinds of number that a goal forecast can speak for or against
OFTEN = 4            # times in the last ten, to call something frequent

# rating -> how to state it as a fact, and the short form for the evidence
FACTS = {
    "xg_for": "create {} xG", "xg_against": "allow {} xG", "goals_for": "score {} goals", "goals_against": "concede {} goals",
    "shots_for": "take {} shots", "shots_against": "allow {} shots",
    "target_for": "have {} shots on target", "target_against": "allow {} shots on target", "corners_for": "win {} corners",
    "corners_against": "concede {} corners", "first_half_for": "score {} goals before half-time",
    "second_half_for": "score {} goals after half-time", "second_half_against": "concede {} goals after half-time",
}


# ---------------------------------------------------------------- What a team's last ten say

def summarise(rows, averages):
    """Counts from the last ten matches: leads, deficits, wasted chances, second halves."""
    recent = rows[-RECENT:]
    halves = [row for row in recent if has(row, "half_for", "half_against")]
    led = [row for row in halves if row["half_for"] > row["half_against"]]
    behind = [row for row in halves if row["half_for"] < row["half_against"]]
    chances = [row for row in recent if averages["xg"] and has(row, "xg_for", "xg_against", "shots_for")]
    good_days = [row for row in chances if row["xg_for"] >= averages["xg"]]
    return SimpleNamespace(
        played=len(recent), halves=len(halves),
        led=len(led), kept=sum(result(row) == "W" for row in led), slipped=sum(result(row) != "W" for row in led),
        behind=len(behind), rescued=sum(result(row) != "L" for row in behind), beaten=sum(result(row) == "L" for row in behind),
        blanks=sum(row["goals_for"] == 0 for row in recent), shut_out=sum(row["goals_against"] == 0 for row in recent),
        after_for=int(sum(row["goals_for"] - row["half_for"] for row in halves)),
        after_against=int(sum(row["goals_against"] - row["half_against"] for row in halves)),
        before_for=int(sum(row["half_for"] for row in halves)), before_against=int(sum(row["half_against"] for row in halves)),
        wasted=sum(row["xg_for"] - row["goals_for"] >= FINISHING for row in good_days),
        harmless=sum(row["shots_for"] >= averages["shots"] and row["xg_for"] < averages["xg"] for row in chances),
        open=sum(row["xg_against"] >= A_LOT * averages["xg"] for row in chances),
        unrewarded=sum(row["xg_for"] - row["xg_against"] >= CLEAR_GAP and result(row) != "W" for row in chances))


class Board(NamedTuple):
    """How a rule would look on a pitch. Our suggestion, never a measured position."""
    line: int      # the back line, from our goal (0) to theirs (100): 15 deep, 35 normal, 55 high
    length: int    # from the back line to the furthest forward: short means compact
    width: int     # 40 narrow, 80 wide
    forward: int   # players committed beyond halfway


def split_sentences(text):
    return re.split(r"(?<=[.?!])\s+", text)


class Side:
    """One team as the rules below see it."""

    def __init__(self, team, chance_to_win, expected_goals, expected_against, percent=None, lineup=None):
        self.name, self.whose = team["name"], possessive(team["name"])
        self.team, self.ratings, self.league = team, team["ratings"], team["competition"]
        self.win, self.percent = chance_to_win, f"{round(chance_to_win * 100) if percent is None else percent}%"
        # Rounded as shown, so that a sentence never disagrees with the number in it.
        self.expected, self.expected_against = round(expected_goals, 1), round(expected_against, 1)
        self.approach = self.asset = None  # set once both teams are known
        self.leads = []  # the ratings its plan builds on, most important first: the instructions have to use them
        self.men = Eleven(lineup)
        self.back, self.front = self.men.back, self.men.front
        self.used, self.said, self.forms = Counter(), set(), Counter()  # wordings used on the page so far, and in this match by either team
        self._upsets = None
        self.recent = summarise(team["rows"], team["averages"])
        self.span = f"last {self.recent.played} {team['history']} matches"
        # Chances say more than goals, but the Champions League data has goals only.
        self.attack_key = "xg_for" if "xg_for" in self.ratings else "goals_for"
        self.defence_key = "xg_against" if "xg_against" in self.ratings else "goals_against"

    def choose(self, ways, them, *seed):
        """The wording the page has used least so far, and never one the opponent already has."""
        match = sorted((self.name, them.name))
        first = pick(range(len(ways)), *match, *seed) + match.index(self.name)
        blank = [self.without_names(way, them) for way in ways]
        fresh = [i for i in range(len(ways)) if blank[i] not in self.said] or list(range(len(ways)))
        best = min(fresh, key=lambda i: (self.wear(blank[i]), (i - first) % len(ways)))
        self.used.update(("sentence", sentence) for sentence in split_sentences(blank[best]))
        self.said.add(blank[best])
        return ways[best]

    def wear(self, blank):
        """How often the page has used the most used sentence in this text. One without a name in it wears out sooner."""
        return max(self.used["sentence", sentence] * (1 if "_" in sentence else 1.6) for sentence in split_sentences(blank))

    def reason(self, ways):
        """A way to say why: first one this team hasn't had yet in this match, then the one the page has used least."""
        best = min(range(len(ways)), key=lambda i: (self.forms[i], self.used["form", i], i))
        self.forms[best] += 1
        self.used["form", best] += 1
        return ways[best]

    def without_names(self, text, them):
        """The sentence behind a sentence: what is left when names and numbers are taken out."""
        names = [self.name, them.name, *self.men.short.values(), *them.men.short.values()]
        for name in ["{us}", "{them}", "{our}", "{their}", *sorted(filter(None, names), key=len, reverse=True)]:
            text = text.replace(name, "_")
        return re.sub(r"\d+(\.\d+)?", "#", text)

    def is_(self, key, *levels):
        return key in self.ratings and can_drive(key) and level(self.ratings[key]) in levels

    def rank(self, key):
        return quality(self.ratings[key]) if key in self.ratings else 0.5

    def fact(self, key):
        """"Leeds allow 1.1 xG a match, the best in the Premier League"."""
        if key == self.attack_key and self.attack != level(self.ratings[key]):
            return f"The forecast gives {self.name} {self.expected:.1f} goals"
        if key == self.defence_key and self.defence != level(self.ratings[key]):
            return f"The forecast has {self.name} conceding {self.expected_against:.1f} goals"
        rating = self.ratings[key]
        amount = f"{rating['exact']:.1f}"
        return f"{self.name} {FACTS[key].format(amount)} a match, {standing(rating, self.league)}"

    def show(self, key, mixed):
        text = show(self.team, FACTS[key], self.ratings[key], mixed)
        if key == self.attack_key and self.attack != level(self.ratings[key]):
            text += f", but the forecast gives them {self.expected:.1f}"
        if key == self.defence_key and self.defence != level(self.ratings[key]):
            text += f", but the forecast has them conceding {self.expected_against:.1f}"
        return text

    # A rank says how a team did against everyone; the forecast is about this
    # opponent. If they clearly disagree, the forecast has the last word.
    @property
    def attack(self):
        rank = level(self.ratings[self.attack_key])
        if self.expected <= HARDLY_ANY:
            return "weak"
        if self.expected >= PLENTY:
            return "strong"
        doubtful = rank == "weak" and self.expected >= USUAL or rank == "strong" and self.expected <= FEW_GOALS
        return "middling" if doubtful else rank

    @property
    def defence(self):
        rank = level(self.ratings[self.defence_key])
        doubtful = (rank == "weak" and self.expected_against <= FEW_GOALS
                    or rank == "strong" and self.expected_against >= MANY_GOALS)
        return "middling" if doubtful else rank


    @property
    def goals(self):
        """How much the forecast expects from them: "few", "some" or "many"."""
        return "few" if self.expected < FEW_GOALS else "many" if self.expected >= MANY_GOALS else "some"

    def agrees(self, key):
        """Does this rank fit the one classification that everything said about the team uses?

        Only the numbers for chances can be overruled by the forecast. The two ends
        are the attack ("..._for") and the defence; corners and halves stand alone.
        """
        if key.split("_")[0] not in CHANCES:
            return True
        return level(self.ratings[key]) == (self.attack if key.endswith("_for") else self.defence)

    def doubted(self, key):
        """Does the forecast for this match speak against this number? Only then may a sentence say so.

        Not the same as "not agrees": shots can rank higher than chances while the forecast is fine with both.
        """
        return self.forecast_against(key) and level(self.ratings[key]) != "weak"

    def forecast_against(self, key):
        """Does the forecast expect a poor day at this end: few goals for us, or many against us?"""
        if key.split("_")[0] not in CHANCES:
            return False
        return self.expected <= FEW_GOALS if key.endswith("_for") else self.expected_against >= MANY_GOALS

    @property
    def upsets(self):
        """What this team took off sides that were clearly stronger: see assets.py."""
        if self._upsets is None:
            self._upsets = against_stronger(self.team)
        return self._upsets

    def lead(self, *keys):
        """The first of these ratings that the plan builds on, or None."""
        return next((key for key in self.leads if key in keys), None)

    @property
    def best(self):
        """The key of its best measure if that is no league strength, else None."""
        return self.asset.key if self.asset and self.asset.level != "strong" else None

    # Words that depend on the predicted formation. Without one, no shape is named.
    @property
    def block(self):
        return {4: "Two banks of four", 3: "Wing-backs back to make a five, the midfield tight in front",
                5: "Five across the back, the midfield tight in front"}.get(self.back, "Two close lines")

    @property
    def extra_forward(self):
        striker = self.men.of("strikers") if self.front == 1 else None
        return f"a second striker beside {striker}" if striker else "a second striker" if self.front == 1 else "another forward"


def gap(us, them):
    """Percentage points between the two chances of winning, as shown. Up to LEVEL they count as equal."""
    return abs(int(us.percent[:-1]) - int(them.percent[:-1]))


def total_goals(us, them):
    return us.expected + them.expected


def situation(us, them):
    lead = us.win - them.win
    return "favourite" if lead >= FAVOURITE else "underdog" if lead <= -FAVOURITE else "even"


def stronger_late(us, them):
    """We score after half-time and they concede there, one of the two clearly, and they are not strong then."""
    return not them.is_("second_half_for", "strong") and (
        us.is_("second_half_for", "strong") and not them.is_("second_half_against", "strong")
        or them.is_("second_half_against", "weak") and not us.is_("second_half_for", "weak"))


def corner_chance(us, them):
    if not {"corners_for", "corners_against"} <= set(us.ratings) & set(them.ratings):
        return False  # a league may lack corners even when the opponent's has them
    return (us.is_("corners_for", "strong") and not them.is_("corners_against", "strong")
            or them.is_("corners_against", "weak") and not us.is_("corners_for", "weak")
            or us.asset == ("corners_for", "middling") and not them.is_("corners_against", "strong"))  # average, but our best
