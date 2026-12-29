# SPDX-License-Identifier: MIT
# Command line entry point. Reads one event bundle, writes one report.
import argparse
import json
import pathlib

from rank_trace_pkg import build_report


def main():
    parser = argparse.ArgumentParser(description="ranking trace observability report")
    parser.add_argument("--input", default="data/seed_events.json")
    parser.add_argument("--output", default="output/report.json")
    args = parser.parse_args()
    payload = json.loads(pathlib.Path(args.input).read_text(encoding="utf-8"))
    report = build_report(payload)
    out = pathlib.Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("queries=%d complete=%d orphans=%d affected=%d" % (
        report["total_queries"], report["complete_traces"],
        report["orphan_spans"], report["affected_any"]))


if __name__ == "__main__":
    main()
