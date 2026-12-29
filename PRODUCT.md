# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Football followers checking what to expect from upcoming Premier League, La Liga and Champions League matches, often on a phone. (Inferred.) Second: recruiters and engineers judging this as a portfolio project.

## Product Purpose
For every upcoming Premier League, La Liga and Champions League match: what went wrong in each team's last ten, what each side should do about it against this opponent, and who should play, next to the chance of each result. Each match opens with a question and the fact behind it. The predicted score is part of the analysis, inside the match page, and never shown outside it. The analysis is the product. It is not a scores app. The league tables and each team's season are there for context, and lead to the analysis: a past match opens with how both teams played, a coming one with the forecast and game plan. Every team's next two matches in each competition always have a full match page.

## Positioning
Every prediction is recorded before kickoff in a public ledger that is never edited, and the site says plainly how often the forecasts are right, next to a simple baseline. (Until December 2026 also next to the bookmakers; the sources allowed for a public site have no odds.)

## Capabilities and Constraints
- Static site (plain HTML, CSS and JavaScript modules, no framework or build step) on Vercel, updated once a day.
- All running costs stay zero.
- The page shares no predicted score in titles, descriptions or link previews. A match is introduced by a question, not by a promise to explain how a team wins.
- Lineup previews exist only for some matches; there are no bookmaker odds.
- Club crests are linked from football-data.org (the owner chose this on 2026-12-23), never copied into the repo. We have no licence for them; remove one if its club asks.
- Data and other people's text are inserted as text only.
- Data only from sources whose terms allow a public website.
- Required credit: "Football data provided by the Football-Data.org API" (section 7.1 of its terms). It stands on `about.html`, which every page links to; the owner wants no list of sources and no small print on the other pages. The terms of the other sources ask for no credit (checked 2026-12-28).

## Brand Commitments
Name: Arbiter. Voice: plain and honest. "Unofficial. Not betting advice."

## Evidence on Hand
Real predictions, backtests and track record in `site/data/predictions.json`; previews in `site/data/previews.json`; example report in `site/data/report.json`. The live record is empty until the first recorded matches are played.

## Product Principles
- The match comes first, the method second, both one step away.
- Few boxes, tags and icons: type, space and the clubs' colours do the work.
- Show uncertainty and weak evidence instead of hiding them.
- Never claim more than the numbers support.

## Accessibility & Inclusion
Readable contrast, keyboard use, reduced motion, and colour never the only signal. Works from 320 px wide.
