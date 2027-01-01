# Arbiter

- Cost stays zero. No scraping of sites whose terms ban it.
- Never commit `api_cache/` or read out the key in `~/.config/matchday/env`.
- `step2_poisson.py` is the user's own exercise: don't solve it for them.
- Coding work beyond a small fix goes through the `orchestrate` skill, including the verifier and judge, before it is published.
- Checks: `python3 -m pytest` and `node --test tests/*.mjs`.

# Lessons
- Claims about football need enough goals or matches behind them; under 5 matches, say it is weak evidence.
- API-Football: match players by id, not name. A subst event's `player` goes off and `assist` comes on. An own goal's `team` is the side that gets the goal.
- Pin a dependency when the code relies on one major version (mcp 2 removed FastMCP).
- When changing `site/format.js`, run the JS tests: one missing constant breaks every page.
- The Gemini worker can only read inside its own worktree: copy plans and mock-ups there first.
- On the site, colour belongs to the clubs, a missing number shows as unknown, never 0, and all times are IST. See DESIGN.md.
- An injury list fetched days before a match is partial: a missing name never means the player is fit.
- A regular who has missed two matches or more rarely starts the next one: he is a close call, not a pick (docs/lineups.md).
- A fact in a sentence is a claim. New wording with numbers needs an independent recalculation before it is published, and `python3 tests/consistency.py site/data/gameplans.json` must find 0 contradictions.
- Pages read only what `footy/pack.py` writes. After changing any data step, run `python3 -m footy.pack`.
- Order of the data steps: build, collect_lineups, lineups, standings, schedule, gameplan (which also writes the past matches), pack. Build reads the shots that earlier runs saved in `api_cache/`, so the daily job restores that first. The free lineup limits (100 a day each) reset at 05:30 IST.
- Run test commands with `set -o pipefail`: `| tail` hides a failure.
