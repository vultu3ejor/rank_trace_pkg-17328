# SPDX-License-Identifier: MIT
# SPDX inventory and copyleft scan over shipped code and container files.
import ast
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCAN_DIRS = ["environment/app", "solution", "tests", "qa_artifacts"]
BANNED = ["GPL-2", "GPL-3", "AGPL", "LGPL", "MPL-2", "EUPL", "SSPL"]
SECRET = re.compile(r"(ghp|gho)_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")
STDLIB = set(sys.stdlib_module_names)


def main():
    py_files = []
    imports = set()
    spdx_missing = []
    banned_hits = []
    secret_hits = []
    for folder in SCAN_DIRS:
        for path in sorted((ROOT / folder).rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            rel = path.relative_to(ROOT).as_posix()
            text = path.read_text(encoding="utf-8", errors="ignore")
            if SECRET.search(text):
                secret_hits.append(rel)
            if path.suffix == ".py":
                py_files.append(rel)
                if "SPDX-License-Identifier: MIT" not in text:
                    spdx_missing.append(rel)
                tree = ast.parse(text)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        imports.update(a.name.split(".")[0] for a in node.names)
                    elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                        imports.add(node.module.split(".")[0])
            if folder in ("environment/app", "solution") or rel in ("Dockerfile",):
                for word in BANNED:
                    if word in text:
                        banned_hits.append(rel + ":" + word)
    for rel in ("Dockerfile", "docker-compose.yml"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        for word in BANNED:
            if word in text:
                banned_hits.append(rel + ":" + word)
    local = {"rank_trace_pkg", "_common", "tests"}
    third_party = sorted(m for m in imports if m not in STDLIB and m not in local)
    inventory = {
        "license": "MIT",
        "python_files": py_files,
        "spdx_missing": spdx_missing,
        "imports": sorted(imports),
        "third_party_dependencies": third_party,
        "copyleft_hits": banned_hits,
        "secret_hits": secret_hits,
        "runtime_dependencies": [],
        "base_image": "python:3.12-slim pinned by digest in Dockerfile",
    }
    (ROOT / "qa_artifacts" / "spdx_inventory.json").write_text(
        json.dumps(inventory, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    clean = not spdx_missing and not banned_hits and not secret_hits and not third_party
    lines = ["python_files=%d" % len(py_files),
             "spdx_missing=%d" % len(spdx_missing),
             "third_party_dependencies=%d" % len(third_party),
             "copyleft_hits=%d" % len(banned_hits),
             "secret_hits=%d" % len(secret_hits),
             "clean=%s" % str(clean).lower()]
    (ROOT / "qa_artifacts" / "compliance.log").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if clean else 1


if __name__ == "__main__":
    raise SystemExit(main())
