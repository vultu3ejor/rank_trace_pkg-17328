# rank_trace_pkg

One ranking pipeline, five stages, one trace. This Harbor task asks the
solver to repair trace correlation, freshness and lag gauges, and per-cause
fault attribution in `environment/app/rank_trace_pkg/`, standard library
only, no network, no live cluster, no dashboard.

Layout: `instruction.md` is the contract. `environment/app/` holds the
degraded baseline plus a deterministic synthetic seed bundle.
`solution/` holds the reference patch, an independently written
alternative patch, and a standard library patch applier so solving works
inside the slim container. `tests/` grades behavior through the command
line on held-out bundles. `milestones/` and `checkpoints/` record the
M1 to M4 chain. `qa_artifacts/` holds the verification entrypoint, real
run logs, mutation and negative control evidence, the model trial record,
and the checksum manifest. `docs/LICENSE_PROVENANCE.md` records sources
and licensing.

Verify everything offline from the repository root:

    bash qa_artifacts/verify_all.sh

Exit code 0 means the baseline fails, both solutions pass, negative
controls are rejected, mutation and milestone gates pass, the SPDX scan
is clean, and the checksum manifest verifies. Exit code 1 means at least
one gate failed. The container builds with `docker compose build` and the
app service runs the seed bundle with no mounts and no network.
