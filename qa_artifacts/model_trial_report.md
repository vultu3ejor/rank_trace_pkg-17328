# Model trial report

Setup: one isolated copy containing only `instruction.md` and the
baseline `environment/app/` tree. The trial model had no access to
`tests/`, `solution/`, checkpoints or QA artifacts during the attempt,
and was instructed to work only inside that copy. Token counts in the
log are builder estimates, not metered billing data.

Attempt: the trial rewrote the five package modules from the written
contract, then self-tested with hand-built bundles covering threshold
boundaries, orphan exclusion, unknown stages, sampled-out spans,
dropped stages, duplicate events, three-cause overlap, missing
versions, out-of-order traces, percentile ranks and the empty bundle.

Seed result: total_queries 620, complete_traces 614, orphan_spans 18,
affected_by_cause index_lag 127, stale_feature 96, scoring_drift 81,
affected_any 273. These match the reference report exactly and
cross-check against the seed fault windows.

Verification after the trial: the trial package was copied into a fresh
repository copy and graded with the full suite. Result: 34 tests,
0 failures, including the anti-cheat static guards.

Ambiguities the trial flagged, all resolved consistently with the
reference: ordering uses non-dropped spans, slice attribution uses the
first gateway event in input order, multiple digit groups concatenate,
and a missing feature version is reported as `missing`. No contract
change was needed. Conclusion: the task is solvable from the written
spec alone, and the spec pins the semantics the tests grade.
