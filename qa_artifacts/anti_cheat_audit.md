# Anti-cheat audit

Method: static scan plus behavior grading on held-out bundles plus
live integration checks.

Static guards live in tests/test_anti_cheat.py. The import
whitelist is the standard library minus a banned set, plus pg8000,
redis, and the application package. Application sources may not
reference grading directories by path, may not use dynamic code
execution, and may not carry secret shaped strings. Presence
checks pin the real clients: pg8000.dbapi with SELECT 1, redis
setex and sadd, and ThreadingHTTPServer, each with finally block
connection cleanup.

Behavior grading runs the command line and service routes on
bundles built inside the tests, with shifted fault windows,
thresholds, slices, sampling, and versions. A memorized seed
report cannot pass those bundles. Negative controls cover partial
correlation and gauge repairs plus a hardcoded worked example, and
the suite rejects all of them.

Live grading runs in the compose verify service against healthy
Postgres, Redis, and api containers. It posts the worked example,
then reads rows, cache keys, TTLs, and command counters directly,
so storage shortcuts cannot pass.

Isolation: the solve service mounts only the starting source tree.
The api image packages only starting source, db/init, fixtures,
and instruction.md. Verification copies the repository to a
temporary directory for every offline gate.
