"""Who holds which job in our predicted eleven, and how to name them in a sentence.

Everything comes from lineups.json: the line a player stands in, his slot from
left to right, his recent starts, and whether he is a doubt. That says where a
man plays, never how well, so no sentence may praise or blame him.
"""
import re

INITIALS = re.compile(r"^(?:[^\W\d_]+\.\s*)+")

# job -> (one of them, several, what to say when no eleven is known)
WORDS = {
    "full-backs": ("full-back", "full-backs", "the full-backs"), "wing-backs": ("wing-back", "wing-backs", "the wing-backs"),
    "wide defenders": ("wide defender", "wide defenders", "the wide defenders"),
    "centre-backs": ("centre-back", "centre-backs", "the centre-backs"),
    "midfielders": ("central midfielder", "central midfielders", "the central midfielders"),
    "wide men": ("wide man", "wide men", "the wide men"),
    "strikers": ("striker", "strikers", "the front line"),
}


def short_names(players):
    """{full name: surname}, or the full name if two share a surname: as shortNames in site/board.js."""
    last = {player["name"]: INITIALS.sub("", player["name"]) or player["name"] for player in players}
    shared = list(last.values())
    return {name: name if shared.count(short) > 1 else short for name, short in last.items()}


def in_words(parts):
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


class Eleven:
    """The jobs of one predicted eleven. lineup: a team from lineups.json, a formation such as "4-3-3", or None."""

    def __init__(self, lineup=None):
        lineup = {"formation": lineup} if isinstance(lineup, str) else lineup or {}
        self.formation, self.players = lineup.get("formation"), lineup.get("players") or []
        self.short = short_names(self.players)
        self.others = {contest["pick"]: contest["other"] for contest in lineup.get("contests") or []}
        rows = [int(part) for part in (self.formation or "").split("-") if part.isdigit()]
        self.back, self.front = (rows[0], rows[-1]) if len(rows) >= 3 else (None, None)
        self.wide_job = {4: "full-backs", 3: "wing-backs", 5: "wing-backs"}.get(self.back, "wide defenders")
        self.jobs = self.find_jobs(rows) if len(rows) >= 3 else {}

    def find_jobs(self, rows):
        lines = {}
        for player in sorted(self.players, key=lambda player: (player["line"], player["slot"])):
            if player["position"] != "G":
                lines.setdefault(player["line"], []).append(player)
        lines = [lines[number] for number in sorted(lines)]
        if [len(line) for line in lines] != rows:
            return {}  # the eleven doesn't match its formation, so no job is certain
        back, middle, front = lines[0], lines[1:-1], lines[-1]
        jobs = {"strikers": front[1:-1] if len(front) == 3 else front, "wide men": [], "behind the striker": []}
        first = middle[0]
        if len(back) == 3:
            jobs |= {"centre-backs": back, "wide": [first[0], first[-1]] if len(first) >= 4 else []}
            first = first[1:-1] if len(first) >= 4 else first
        else:
            jobs |= {"centre-backs": back[1:-1], "wide": [back[0], back[-1]]}
            if len(first) >= 4:
                jobs["wide men"], first = [first[0], first[-1]], first[1:-1]
        # In a line of three the one in the middle; a pair or a single man as they are.
        jobs["midfielders"] = first[1:-1] if len(first) == 3 else first
        if len(front) == 3:
            jobs["wide men"] = [front[0], front[-1]]
        if len(middle) > 1:
            last = middle[-1]
            if len(last) >= 3:
                jobs["wide men"] = [last[0], last[-1]]
            jobs["behind the striker"] = last[1:-1] if len(last) == 3 else last if len(last) <= 2 else []
        return jobs

    def name(self, player):
        """The surname on the board, with a warning if he may not play."""
        short, other = self.short[player["name"]], self.others.get(player["name"])
        if player.get("doubt"):
            stand_in = f"; {INITIALS.sub('', other)} is next in line" if other else ""
            return f"{short} (a doubt{stand_in})"
        return f"{short} (if he starts)" if player["starts"] * 2 < player["of"] else short

    def of(self, job):
        """The players with a job, by name, or None. "Ünal", "Romero and Gudelj"."""
        found = self.jobs.get("wide" if job == self.wide_job else job)
        return in_words([self.name(player) for player in found]) if found else None

    def called(self, job, fallback=None):
        """"striker Ünal", "full-backs Hall and Livramento", or "the full-backs" without an eleven."""
        one, several, unknown = WORDS[job]
        names = self.of(job)
        if not names:
            return fallback or unknown
        return f"{one if len(self.jobs['wide' if job == self.wide_job else job]) == 1 else several} {names}"

    @property
    def wide(self):
        return self.called(self.wide_job)

    def one_wide(self, which):
        """One of the two wide defenders, 0 for the left: "full-back Hall", or "one full-back"."""
        found = self.jobs.get("wide")
        word = WORDS[self.wide_job][0]
        return f"{word} {self.name(found[which])}" if found else f"one {word}"
