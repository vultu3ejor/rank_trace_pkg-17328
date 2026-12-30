# rank_trace_pkg

One ranking pipeline, five stages, one trace. This Harbor task asks
the solver to repair trace correlation, freshness and lag gauges,
and per-cause fault attribution in `environment/app/`, version
3.0.0, against live Postgres, Redis, and HTTP services.

Layout: `instruction.md` is the contract. `environment/app/` holds
the starting baseline, the deterministic synthetic seed bundle, and
the service entry points. `db/init/` holds the single schema file.
`fixtures/` holds the worked example bundle. `solution/` holds the
reference patch, an independently written alternative patch, and
the solve script. `tests/` grades behavior through the command
line, the service routes, anti-cheat scans, and live integration
checks. `milestones/` and `checkpoints/` record the m1 to m4
chain. `qa_artifacts/` holds the offline verification entrypoint,
run logs, mutation and negative control evidence, the SPDX
inventory, and the checksum manifest.

Dependencies are pinned in `requirements.lock`: pg8000 1.31.2 for
Postgres and redis 5.2.1 for Redis. The Dockerfile installs them
with pip and packages only the starting source, db/init, fixtures,
and instruction.md. Compose runs postgres:16.4-alpine,
redis:7.2-alpine, the api service, a solve profile that mounts
only starting source, and a verify profile that runs the full
suite against healthy services on an internal bridge network.

Verify offline from the repository root:

    sh qa_artifacts/verify_all.sh

Exit code 0 means the baseline fails, both solutions pass, negative
controls are rejected, mutation and milestone gates pass, the
compliance scan is clean, and the checksum manifest verifies.
Live verification runs through compose:

    docker compose run --rm verify

The seed report reads 620 queries, 614 complete traces, 18 orphan
spans and 273 affected queries split index_lag 127, stale_feature
96 and scoring_drift 81, with overlaps counted once in the union.
