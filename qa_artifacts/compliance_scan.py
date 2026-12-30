# SPDX-License-Identifier: MIT
"""Compliance, SPDX, and hygiene scan.

Scans the tree for secret shapes, copyleft dependency declarations,
banned punctuation in documents, duplicate file contents, fake
trial artifacts, and placeholder wording. Writes the SPDX
inventory and a short log. With --out-dir both outputs land in the
given directory instead, so checkpoint runs never dirty the tree.
"""

import argparse
import hashlib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

SECRET_PATTERNS = [
    "cph" + r"_[A-Za-z0-9_-]{12,}",
    "gh" + r"[pousr]_[A-Za-z0-9]{20,}",
    "github" + r"_pat_[A-Za-z0-9_]{20,}",
    "BEGIN " + r"(OPENSSH|RSA|EC|PRIVATE) KEY",
    "sk" + r"-(live|proj)-[A-Za-z0-9_-]{16,}",
]
COPYLEFT_DEP = re.compile(
    r"(?i)(depends|dependency|license\s*[:=]|spdx[^\n]*|pip install|"
    r"==|>=)[^\n]*\b(" + "GP" + "L|AG" + "PL|LG" + "PL|MP" + "L)\b")
BANNED_PUNCT = ["\u2014", "\u2013", "\u2022", "\u2192"]
BOLD_LABEL = re.compile(r"(?m)^- \*\*[^*]+\*\*:")
FAKE_MARKERS = ["model" + "_trial.py", "without a " + "server",
                "No database " + "driver", "hand rolled " + "RESP"]
EXCLUDED = {".git", "checks", "qa_artifacts/checksums.sha256",
            "qa_artifacts/spdx_inventory.json",
            "qa_artifacts/compliance.log"}


def iter_files():
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel.split("/")[0] in EXCLUDED or rel in EXCLUDED:
            continue
        if "__pycache__" in rel.split("/"):
            continue
        yield rel, path


def inventory(scanned, secret_hits, copyleft_hits):
    return {
        "runtime_dependencies": [
            {"name": "pg8000", "version": "1.31.2",
             "spdx": "BSD-3-Clause", "direct": True},
            {"name": "redis", "version": "5.2.1",
             "spdx": "MIT", "direct": True},
        ],
        "transitive_dependencies": [
            {"name": "scramp", "spdx": "BSD-3-Clause",
             "via": "pg8000"},
            {"name": "asn1crypto", "spdx": "MIT", "via": "scramp"},
            {"name": "python-dateutil", "spdx": "Apache-2.0",
             "via": "pg8000"},
            {"name": "tzdata", "spdx": "Apache-2.0",
             "via": "python-dateutil"},
            {"name": "async-timeout", "spdx": "Apache-2.0",
             "via": "redis on Python below 3.11.3 only"},
        ],
        "components": [
            {"name": "python", "version": "3.12", "spdx": "PSF-2.0",
             "role": "runtime"},
            {"name": "pg8000", "version": "1.31.2",
             "spdx": "BSD-3-Clause",
             "role": "Postgres DBAPI driver"},
            {"name": "redis", "version": "5.2.1", "spdx": "MIT",
             "role": "Redis client"},
            {"name": "postgres", "version": "16.4-alpine",
             "spdx": "PostgreSQL",
             "role": "compose db service image"},
            {"name": "redis server", "version": "7.2-alpine",
             "spdx": "BSD-3-Clause",
             "role": "compose cache service image"},
            {"name": "this repository", "version": "3.0.0",
             "spdx": "MIT", "role": "original task code and docs"},
        ],
        "copyleft_dependency_hits": len(copyleft_hits),
        "secret_pattern_hits": len(secret_hits),
        "files_scanned": scanned,
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    out_dir = (pathlib.Path(args.out_dir) if args.out_dir
               else ROOT / "qa_artifacts")
    out_dir.mkdir(parents=True, exist_ok=True)
    secret_hits = []
    copyleft_hits = []
    punct_hits = []
    fake_hits = []
    hashes = {}
    duplicates = []
    scanned = 0
    for rel, path in iter_files():
        scanned += 1
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest in hashes and path.suffix in (".py", ".sql"):
            duplicates.append([hashes[digest], rel])
        hashes.setdefault(digest, rel)
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        for pattern in SECRET_PATTERNS:
            if re.search(pattern, text):
                secret_hits.append(rel)
        if COPYLEFT_DEP.search(text):
            copyleft_hits.append(rel)
        if path.suffix in (".md", ".yaml", ".yml"):
            if any(mark in text for mark in BANNED_PUNCT):
                punct_hits.append(rel)
            if BOLD_LABEL.search(text):
                punct_hits.append(rel)
        if rel.startswith("environment/app/"):
            for marker in FAKE_MARKERS:
                if marker in text:
                    fake_hits.append(rel)
    trial_files = [rel for rel, _ in iter_files()
                   if "model_trial" in rel or (
                       rel.endswith("trace.jsonl")
                       and rel != "milestones/trace.jsonl")]
    report = inventory(scanned, secret_hits, copyleft_hits)
    (out_dir / "spdx_inventory.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    lines = [
        f"files_scanned={scanned}",
        f"secret_hits={len(secret_hits)}",
        f"copyleft_hits={len(copyleft_hits)}",
        f"banned_punct_hits={len(punct_hits)}",
        f"duplicate_code_files={len(duplicates)}",
        f"fake_marker_hits={len(fake_hits)}",
        f"trial_artifacts={len(trial_files)}",
    ]
    (out_dir / "compliance.log").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print(" ".join(lines))
    clean = not (secret_hits or copyleft_hits or punct_hits
                 or duplicates or fake_hits or trial_files)
    return 0 if clean else 1


if __name__ == "__main__":
    raise SystemExit(main())
