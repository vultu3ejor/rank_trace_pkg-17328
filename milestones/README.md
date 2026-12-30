# Milestones

m1 is the starting baseline over the seeded bundle. m2 repairs
correlation and span grouping, because every later statistic joins
on the canonical trace id. m3 repairs gauges, version drift, and
per-cause attribution on top of m2. m4 completes the report
contract, including ordering, exemplars, and slice accounting, and
the live Postgres, Redis, and HTTP paths.

Each checkpoint directory holds a verify.sh gate, a state file, and
for m2 onward a cumulative patch from the baseline. Gates run in a
scratch copy and leave this tree untouched. The milestone replay
in qa_artifacts/run_milestones.py checks the DAG is acyclic and
runs every gate.
