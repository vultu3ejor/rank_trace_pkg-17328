# SPDX-License-Identifier: MIT
# Minimal unified diff applier, standard library only. Supports the
# context hunks shipped in this repository, with an optional path prefix
# strip for the container layout where the app lives at /app.
import argparse
import pathlib
import re
import sys

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def parse(text):
    files = []
    current = None
    hunk = None
    for line in text.splitlines(keepends=True):
        if line.startswith("--- "):
            current = {"old": line[4:].strip(), "new": "", "hunks": []}
            files.append(current)
            hunk = None
        elif line.startswith("+++ ") and current is not None:
            current["new"] = line[4:].strip()
        elif line.startswith("@@ ") and current is not None:
            match = HUNK.match(line)
            hunk = {"start": int(match.group(1)), "lines": []}
            current["hunks"].append(hunk)
        elif hunk is not None and line[:1] in (" ", "+", "-", "\\"):
            hunk["lines"].append(line)
    return files


def apply_file(root, strip, entry):
    rel = entry["new"]
    if rel.startswith("b/"):
        rel = rel[2:]
    if strip and rel.startswith(strip):
        rel = rel[len(strip):]
    target = root / rel
    original = target.read_text(encoding="utf-8").splitlines(keepends=True) if target.exists() else []
    out = []
    cursor = 0
    for hunk in entry["hunks"]:
        start = hunk["start"] - 1 if hunk["start"] > 0 else 0
        if start < cursor:
            raise SystemExit("overlapping hunks in " + rel)
        out.extend(original[cursor:start])
        cursor = start
        for line in hunk["lines"]:
            tag, body = line[0], line[1:]
            if tag == " ":
                if cursor >= len(original) or original[cursor] != body:
                    raise SystemExit("context mismatch in " + rel)
                out.append(body)
                cursor += 1
            elif tag == "-":
                if cursor >= len(original) or original[cursor] != body:
                    raise SystemExit("removal mismatch in " + rel)
                cursor += 1
            elif tag == "+":
                out.append(body)
    out.extend(original[cursor:])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("".join(out), encoding="utf-8")
    return rel


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--strip-prefix", default="")
    parser.add_argument("patch")
    args = parser.parse_args()
    root = pathlib.Path(args.root)
    entries = parse(pathlib.Path(args.patch).read_text(encoding="utf-8"))
    if not entries:
        raise SystemExit("no file diffs found")
    for entry in entries:
        print("patched", apply_file(root, args.strip_prefix, entry))


if __name__ == "__main__":
    main()
