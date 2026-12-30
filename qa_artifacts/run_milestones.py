# SPDX-License-Identifier: MIT
"""Milestone DAG and checkpoint script gate.

The DAG must be acyclic, every checkpoint must point at a real
directory holding an executable verify.sh, and each verify.sh
must exit zero in a scratch copy without touching this tree.
"""

import json
import os
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import ENV, ROOT


def check_dag():
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text(
        encoding="utf-8"))
    nodes = {row["id"]: row for row in dag["milestones"]}
    state = {}

    def visit(node_id):
        mark = state.get(node_id, 0)
        if mark == 1:
            return False
        if mark == 2:
            return True
        state[node_id] = 1
        for dep in nodes[node_id].get("depends_on", []):
            if dep not in nodes or not visit(dep):
                return False
        state[node_id] = 2
        return True

    acyclic = all(visit(node_id) for node_id in nodes)
    checkpoints = []
    for row in dag["milestones"]:
        target = ROOT / row["checkpoint"]
        script = target / "verify.sh"
        checkpoints.append({
            "id": row["id"], "checkpoint": row["checkpoint"],
            "dir_exists": target.is_dir(),
            "verify_exists": script.is_file(),
            "verify_executable": os.access(script, os.X_OK),
        })
    return acyclic, checkpoints


def main():
    acyclic, checkpoints = check_dag()
    results = []
    ok = acyclic and all(
        row["dir_exists"] and row["verify_exists"]
        and row["verify_executable"] for row in checkpoints)
    for row in checkpoints:
        script = ROOT / row["checkpoint"] / "verify.sh"
        proc = subprocess.run(["sh", str(script)], cwd=ROOT,
                              capture_output=True, text=True,
                              env=ENV, timeout=300)
        passed = proc.returncode == 0
        ok = ok and passed
        results.append({**row, "verify_exit": proc.returncode,
                        "passed": passed})
        print(f"checkpoint {row['id']} exit={proc.returncode}")
    report = {"acyclic": acyclic, "checkpoints": results,
              "passed": ok}
    (ROOT / "qa_artifacts" / "milestones_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"milestones acyclic={acyclic} passed={ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
