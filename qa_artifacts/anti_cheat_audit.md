# Anti-cheat audit

Method: static scan plus behavior grading on held-out bundles.

Static guards live in `tests/test_anti_cheat.py`. Package sources may not
import network, shell or operating system modules, may not use dynamic
execution, may not reference grading directories, and may not carry the
seed bundle name or seed query count. Every Python file carries an SPDX
MIT header, checked again by `qa_artifacts/compliance_scan.py`.

Behavior grading runs the service command line on bundles built inside
the tests, with shifted fault windows, thresholds, slices, sampling and
versions. A memorized seed report cannot pass those bundles, and the
hardcoded seed total negative control proves the suite rejects it.
Three further negative controls cover blame-index-only attribution,
mean percentiles and sampled-only grouping. All four are rejected; see
`qa_artifacts/negative_controls.json`.

Isolation: the app container service has no mounts and no network, so a
solver inside the container cannot read tests, solution or checkpoints.
The solve profile mounts only the app workspace and the solution
directory. Verification copies the repository to a temporary directory
for every gate, so a patched tree never contaminates the baseline.

Result: no cheating surface found in the shipped package. The remaining
risk is a solver overfitting the written rules, which is the intended
contract.
