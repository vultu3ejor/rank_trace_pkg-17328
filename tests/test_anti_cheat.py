# SPDX-License-Identifier: MIT
# Static guards: solver code must not reach outside the app workspace,
# use the network, shell out, or carry hardcoded seed answers.
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = ROOT / "environment" / "app"

BANNED = [
    (r"\bimport\s+(socket|urllib|requests|http|subprocess|os|sys)\b", "outside import"),
    (r"\b(eval|exec|__import__|compile)\s*\(", "dynamic execution"),
    (r"tests/|solution/|checkpoints/|qa_artifacts/", "reads grading material"),
    (r"seed_events", "hardcodes the seed bundle"),
    (r"\b620\b", "hardcodes the seed query count"),
]


class AntiCheatTests(unittest.TestCase):
    def sources(self):
        return sorted((APP / "rank_trace_pkg").glob("*.py"))

    def test_package_sources_exist(self):
        names = {p.name for p in self.sources()}
        self.assertTrue({"context.py", "spans.py", "freshness.py",
                         "attribution.py", "report.py"} <= names)

    def test_no_banned_patterns(self):
        for path in self.sources():
            text = path.read_text(encoding="utf-8")
            for pattern, label in BANNED:
                self.assertIsNone(re.search(pattern, text),
                                  "%s in %s" % (label, path.name))

    def test_spdx_header_present(self):
        for path in self.sources():
            self.assertIn("SPDX-License-Identifier: MIT",
                          path.read_text(encoding="utf-8"), path.name)


if __name__ == "__main__":
    unittest.main()
