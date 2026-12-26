#!/bin/bash
# All acceptance checks, offline on frozen data (data/). Prints failures and one summary line per part. PROJECT_ROOT=... checks another tree.
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 2
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
r=0; pids=(); parts=(static plan lineup synth score site favourites back pack stage balance)
for part in "${parts[@]}"; do python3 "${part}_checks.py" > "$T/$part" 2>&1 & pids+=($!); done
for i in "${!parts[@]}"; do wait "${pids[$i]}" || r=1; cat "$T/${parts[$i]}"; done
[ $r = 0 ] && echo "ALL CHECKS PASSED" || echo "SOME CHECKS FAILED"
exit $r
