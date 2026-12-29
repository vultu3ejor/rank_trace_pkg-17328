# Milestones

M1 correlation repair comes first because every later statistic joins on
the canonical trace id. M2 gauges and M3 attribution both depend on M1
and can proceed in either order. M4 evidence depends on M2 and M3.
Each checkpoint directory holds a machine readable gate plus a short
note. `qa_artifacts/run_milestones.py` replays all four gates against a
reference-patched copy and writes `qa_artifacts/milestones_report.json`.
`trace.jsonl` records timestamp, wait and token estimates per milestone
for the build that produced this package. Token counts are estimates
recorded by the builder, not metered billing data.
