# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Football followers checking what to expect from upcoming Premier League, La Liga and Champions League matches, often on a phone. (Inferred.) Second: recruiters and engineers judging this as a portfolio project.

## Product Purpose
For each upcoming match: win, draw and loss chances, the likeliest score, recent form and past meetings, and, where data allows, likely lineups and tactical advice for both teams. Success is a visitor understanding a match in seconds and trusting the numbers because the record is shown.

## Positioning
Every prediction is recorded before kickoff in a public ledger that is never edited, and the site says plainly how the model compares with the bookmakers, including where it loses.

## Capabilities and Constraints
- Static site (plain HTML, CSS and JavaScript modules, no framework or build step) on GitHub Pages, updated once a day.
- All running costs stay zero.
- Lineup previews exist only for some matches; Champions League has no bookmaker comparison.
- Club crests are linked from football-data.org (the owner chose this on 2026-12-23), never copied into the repo. We have no licence for them; remove one if its club asks.
- Data and other people's text are inserted as text only.
- Required credits: football-data.co.uk, openfootball and "Football data provided by the Football-Data.org API".

## Brand Commitments
Name: Matchday Model. Voice: plain and honest. "Unofficial. Not betting advice."

## Evidence on Hand
Real predictions, backtests and track record in `site/data/predictions.json`; previews in `site/data/previews.json`; example report in `site/data/report.json`. The live record is empty until the first recorded matches are played.

## Product Principles
- The match comes first, the method second, both one step away.
- Show uncertainty and weak evidence instead of hiding them.
- Never claim more than the numbers support.

## Accessibility & Inclusion
Readable contrast, keyboard use, reduced motion, and colour never the only signal. Works from 320 px wide.
