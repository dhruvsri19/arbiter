"""Step 1: what does the data say before we model anything?"""
from data import LEAGUES, load_matches

for code, name in LEAGUES.items():
    m = load_matches(code)
    print(f"\n{name}: {len(m)} matches, {m.date.min():%d %b %Y} to {m.date.max():%d %b %Y}")

    # 1. How often does each result happen?
    share = m["result"].value_counts(normalize=True)
    print(f"  Home win {share['H']:.1%} | Draw {share['D']:.1%} | Away win {share['A']:.1%}")

    # 2. How many goals are scored?
    print(f"  Goals per match: home {m.home_goals.mean():.2f}, away {m.away_goals.mean():.2f}")

    # 3. How often is the bookmakers' favourite right? Lowest odds = favourite.
    odds = m.dropna(subset=["odds_h", "odds_d", "odds_a"])
    favourite = odds[["odds_h", "odds_d", "odds_a"]].idxmin(axis=1).str[-1].str.upper()
    print(f"  Favourite wins: {(favourite == odds.result).mean():.1%} of {len(odds)} matches with odds")
