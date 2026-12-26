#!/bin/bash
# Runs every project check in parallel; non-zero if any fails.
set -o pipefail
cd "$(git rev-parse --show-toplevel)" || exit 2
python3 -m pytest -q --tb=short 2>&1 | tail -25 & a=$!
python3 -m compileall -q footy data.py step1_explore.py & b=$!
(for f in site/*.js; do node --check "$f" || exit 1; done; node --test tests/*.mjs 2>&1 | grep -E '^. (tests|pass|fail)|not ok|Error' ; exit ${PIPESTATUS[0]}) & c=$!
r=0
for p in $a $b $c; do wait $p || r=1; done
exit $r
