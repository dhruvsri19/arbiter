# Suggested lineups

`python3 -m footy.lineups` writes `site/data/lineups.json`: a formation, eleven
players, the close calls, the injury news and the evidence for each team of
each upcoming fixture. It is a proposal to argue with. It knows nothing about
training or what a coach has said.

## Where past lineups come from

| Team | Source | Matches used |
|---|---|---|
| Premier League and La Liga, in every competition | Highlightly | its league matches |
| Every other Champions League team | API-Football, with match numbers from TheSportsDB | its Champions League matches |

All are free. The two sources give the same player different numbers, so a team
only ever uses one of them. `python3 -m footy.collect_lineups` downloads what is
missing, lineups first, and saves every answer, so it can be stopped and rerun.

A league team's Champions League lineups are not used, and neither are the
domestic lineups of teams from other leagues. Both are gaps: a coach often
rotates between the two.

In the Champions League, TheSportsDB's rounds 1 to 3 also contain the summer's
qualifying matches, which we skip by date. The knockout rounds have other numbers and must be added to
`ROUNDS` in February. Until then the league-stage lineups keep being used.

The sources sometimes give a young player no number, or one player two. We make
up a number for the first, and join the second if the names agree and the two
were never in the same squad.

## How the eleven is chosen

1. **Formation.** The one used most, where a match four games ago counts half
   as much as the last one.
2. **Credit.** Every start earns a player credit for the place he played in,
   with the same weighting. Places nearby get part of it, so a left-back is
   also a candidate for left wing-back.
3. **Who is out.** A player sent off in the team's last match, for its next one
   in that competition. Anyone on the newest injury list. And anyone missing
   from the last two squads: if no list names him, we only say that he was
   missing, because the data does not say why.
4. **The eleven.** All eleven places are filled together, for the highest total
   credit (the "assignment problem", solved by SciPy). A midfielder never
   listed as a defender does not play at the back, and only a goalkeeper goes
   in goal, unless there is no other way to name eleven.

`tactics.predict_lineup` does steps 1, 3 and 4 with only four positions
(goalkeeper, defender, midfielder, forward). It can name two right-backs and no
left-back, which looks wrong on a pitch. This version adds the exact place. It
is not more accurate at naming the players, as shown below.

## Team news

`news` holds what API-Football's injury lists say, plus what the squads show.
The lists come per match, so every entry names the match (`as_of`), and
`news_as_of` is the match of the newest complete list. `null` means there is
none: that is not good news, and neither is an empty list. At most six players
per team are shown, those with the most starts first.

**Early lists.** A list asked for before the day before the match holds little
more than the long-term cases. On 23 December 2026, Hull had seven names for
their last match and one for the next. So an early list adds names but clears
nobody, and the list of the match before still counts.

| Status | Meaning | In the eleven? |
|---|---|---|
| `out` | listed as missing and not cleared since | never |
| `doubt` | listed as questionable, or sent off with a ban of unknown length | only a clear regular who has not missed a match with it, marked `"doubt": true` |
| `back` | on an earlier list but not on a newer complete one, or seen again after two or more missed squads | only a clear regular who missed at most one match; others who have started are a close call |

- **Clear regular**: started 3 or more matches, and at least 75% of those he was
  in the squad for. The matches a returning regular missed do not count against him.
- **A list for the previous match** is often the newest there is. The text says
  so, and adds that the player may have recovered.
- **Coming back from injury.** A regular who has missed two matches or more since
  his last start is not picked until he has started again. One who is still a
  doubt after missing a match is not picked either. Both are close calls. This
  is not for bans and rests: those players are fit. The numbers are below.
- **Old lists.** After 10 days without news of a listed player we say that he may
  be fit again. He stays out of the eleven until he is seen, as a close call.
- **Long-term injuries** (cruciate ligament, Achilles, broken bones, surgery)
  never end because a list is silent. The player has to be in a squad again.
- **More than three returns at once** from one list are not believed: we treat
  that list as unfinished.
- **An injury counts in every competition**, a ban only in its own.
- **Some reasons end with the match**: a ban for yellow cards, or a loan player
  who may not face his own club.
- **The lineup overrules the list**: a listed player who was in the squad after
  all is not reported.
- **Names.** For teams from Highlightly, the surname and first initial must fit
  exactly one player of the team. Otherwise the news is shown, the eleven stays
  as it was, and `starts` is `null`.
- Lists older than five weeks are ignored.
- The source calls some torn ligaments "Jumpers Knee", so we write "knee problem".

The accuracy below was measured without injury lists, because we have none for
past matches. We expect them to help, but have not shown it.

### Do regulars start straight after an injury?

Mostly not. Measured on 30 December 2026 on 1,517 matches of 2015/16 (Premier
League, La Liga, Serie A and Ligue 1, StatsBomb open data). "Regular" is the
clear regular above. The data does not say why someone was missing, so bans of
one match are in it, but in the rows from 1 on not absences after a red card.

| Squads missed in a row | Times | Started the next match | Started, if he was in that squad |
|---|---|---|---|
| none | 22,643 | 80% | 88% |
| 1 | 1,771 | 45% | 78% |
| 2 | 732 | 21% | 61% |
| 3 | 457 | 13% | 50% |
| 4 | 335 | 14% | 56% |
| 5 or more | 569 | 8% | 44% |

We then replayed those matches with this method. When nothing is known about the
missing regular, the man who would come in for him starts more often: 55% against
47% after one missed match, 61% against 23% after two. When the regular is known
to be in the squad, he is still the better guess after two missed matches (65%
against 49%). From three on it is about even, and from five he is not. A regular who is back on the bench but has not started
again starts 49% of the time, his replacement 58% (97 cases).

An injury list never says that someone will be in the squad. That is why a
player who was cleared after one match is picked, and one who missed more is
not. This last choice is partly judgement: if every cleared player were in the
squad, picking those who missed exactly two matches would be better.

We could check only 13 players listed as questionable, all from 19 to 21 December
2026. None of the seven who had missed the match before started, and three of
the other six did. That is weak evidence, but it points the same way.

## Which way is left

`line` 1 is the goalkeeper and the highest line the attack. `slot` 1 is the
team's own left, seen from behind its goal. We checked both sources against
players whose side is well known:

| Source | Slot 1 (left) | Last slot (right) |
|---|---|---|
| Highlightly | Robertson, Kerkez, Mykolenko, Doku | Pedro Porro, Kudus, Madueke |
| API-Football | Balde, Raphinha, Nuno Mendes | Koundé, Yamal, Hakimi |

## How good is it?

`python3 -m footy.lineups --check` replays the past: it guesses each lineup from
the team's earlier matches only. The simplest rival is "the same eleven as last
time". Measured on 23 December 2026:

| Matches | Earlier matches needed | Lineups | Right, of 11 | Same as last time | Formation right |
|---|---|---|---|---|---|
| Premier League 2026/27 | 1 | 66 | 8.73 | 8.73 | 83% |
| | 3 | 26 | 8.88 | 8.88 | 85% |
| La Liga 2026/27 | 1 | 66 | 8.41 | 8.29 | 67% |
| | 3 | 26 | 8.38 | 8.08 | 77% |
| Champions League 2026/27 | 1 | 66 | 7.62 | 7.68 | 58% |
| Barcelona and Real Madrid's matches, 2022/23 to 2024/25 | 3 | 18 | 6.94 | 6.67 | 44% |

So we name between seven and nine of the eleven starters, **about as many as
repeating the last lineup**. We are slightly ahead in La Liga and slightly behind
in the Champions League, and both gaps are too small to rely on after so few
matches. What the method adds is a sensible place for each player, who replaces
a missing one, and where the choice is close.

Champions League teams are the hardest: we only have three matches each, weeks
apart, and coaches rotate. In January the last of them is six weeks old.

These matches cover only a few weeks. The settings were chosen by judgement. We
compared a few values for how much a start counts in places far away, and the
differences were small (at most 0.04 right players in the Premier League), so we
kept the one giving the most natural places.

## Confidence

- **low**: fewer than 3 matches.
- **good**: 5 or more matches, the latest at most 14 days before and downloaded
  with its events, at most one missing regular, and an eleven that started at
  least 70% of the matches on average.
- **fair**: everything else.

These are plain rules, not measured chances. `starts` and `of` show how often
each player started in the matches used.

## Advice

Each point needs a minimum of evidence, or it is not made. Under five matches
the text says the evidence is weak.

| Point | Needs |
|---|---|
| Cover for a missing player | he would otherwise be in our eleven |
| A longer look at a substitute | goals or assists after coming on, in 2 matches or more |
| One formation over another | 3 matches of each, and 1 point a match between them |
| Keep the side together | 2 changes a match or fewer, and 1.5 points a match or more |
| Settle on an eleven | 5 changes a match or more, and 1 point a match or fewer |

Results are not proof: a settled side may be winning because its opponents were
weak or because nobody was injured.

"Changes" compares a match with the team's previous one in the same competition,
and is empty if that one is not downloaded.
