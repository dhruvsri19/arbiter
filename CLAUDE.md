# Matchday Model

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
- On the site, green means the likeliest result or a win, and a missing number shows as unknown, never 0.
